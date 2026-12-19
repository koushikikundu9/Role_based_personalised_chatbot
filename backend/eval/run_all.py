import argparse
import json
import re
from pathlib import Path
from time import perf_counter

from app import retrieval
from eval.test_all import (
    ACADEMIC_TESTS,
    POLICY_TESTS,
    SECTION,
    TESTS,
    access_results,
    retrieval_scores,
    run_tests,
)

OUTPUT_DIR = Path(__file__).resolve().parent
RETRIEVAL_SETS = ("Clean", "Messy", "Paraphrased")


def run_all(name, only=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("name may contain only letters, numbers, underscores, and hyphens")
    started = perf_counter()
    print(f"Starting evaluation: {name}", flush=True)

    print(
        "Phase 1/3: evaluating retrieval quality. "
        "The first query may take longer while models load.",
        flush=True,
    )
    retrieval_results = retrieval_scores()
    print("Retrieval evaluation complete.", flush=True)

    selected_tests = TESTS + POLICY_TESTS + ACADEMIC_TESTS
    if only:
        selected_tests = [t for t in selected_tests if t[0] in only]
    print(f"Phase 2/3: running {len(selected_tests)} chatbot tests...", flush=True)
    rows = run_tests(selected_tests)
    retrieval._ranked.cache_clear()

    # runs last because it adds and deletes a temporary document in the real store
    print("Phase 3/3: checking document access rules...", flush=True)
    access = access_results()
    retrieval._ranked.cache_clear()
    print(
        f"Access checks complete: {sum(ok for _, ok in access)}/{len(access)} passed.",
        flush=True,
    )

    print("Saving results...", flush=True)
    result_path = OUTPUT_DIR / f"results_{name}.json"
    review_path = OUTPUT_DIR / f"review_{name}.txt"
    result_path.write_text(
        json.dumps(
            build_result(rows, access, retrieval_results),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    review_path.write_text(
        "\n".join(
            f"Q: {row['q']}\nAuto-check: {'PASS' if row['ok'] else 'FAIL'}\n"
            f"{row['out']}\nYour grade (correct / partial / wrong): \n"
            f"{'-' * 60}\n"
            for row in rows
        ),
        encoding="utf-8",
    )
    print(f"Saved results to {result_path}", flush=True)
    print(f"Saved manual review to {review_path}", flush=True)
    summary(name)
    print(f"Evaluation finished in {perf_counter() - started:.1f}s.", flush=True)


def summary(*names):
    data = {
        name: json.loads(
            (OUTPUT_DIR / f"results_{name}.json").read_text(encoding="utf-8")
        )
        for name in names
    }
    print("\n" + f"{'SECTION':<36}" + "".join(f"{name:>22}" for name in names))
    for group, label in SECTION.items():
        line = f"{label:<36}"
        for name in names:
            rows = [row for row in data[name]["rows"] if row["group"] == group]
            value = (
                f"{sum(row['ok'] for row in rows)}/{len(rows)}  "
                f"{sum(row['secs'] for row in rows) / len(rows):5.1f}s"
                if rows
                else "-"
            )
            line += value.rjust(22)
        print(line)
    print("\nOVERALL EVALUATION METRICS")
    print(f"{'Precision@5':<36}" + "".join(
        f"{retrieval_metric(data[name], 'precision5'):>22}" for name in names
    ))
    print(f"{'Recall@5':<36}" + "".join(
        f"{retrieval_metric(data[name], 'recall5'):>22}" for name in names
    ))
    print(f"{'Answer accuracy':<36}" + "".join(
        f"{answer_accuracy(data[name]):>22}" for name in names
    ))
    print(f"{'Authorization accuracy':<36}" + "".join(
        f"{authorization_accuracy(data[name]):>22}" for name in names
    ))
    print(f"{'Average response time':<36}" + "".join(
        f"{average_response_time(data[name]):>22}" for name in names
    ))
    for label in RETRIEVAL_SETS:
        print(
            f"{'Retrieval ' + label + ' (P@5, R@5, MRR)':<36}"
            + "".join(
                f"{data[name]['retrieval'][label].get('precision5', data[name]['retrieval'][label]['hit5'] / 5):.0%}, "
                f"{data[name]['retrieval'][label].get('recall5', data[name]['retrieval'][label]['hit5']):.0%}, "
                f"{data[name]['retrieval'][label]['mrr']:.2f}".rjust(22)
                for name in names
            )
        )
    print(
        f"{'TOTAL answer tests':<36}"
        + "".join(
            f"{sum(row['ok'] for row in data[name]['rows'])}/"
            f"{len(data[name]['rows'])}".rjust(22)
            for name in names
        )
    )


def build_result(rows, access, retrieval_results):
    data = {"rows": rows, "access": access, "retrieval": retrieval_results}
    data["overall"] = overall_metrics(data)
    return data


def overall_metrics(data):
    rows = data.get("rows", [])
    access = data.get("access", [])
    correct = sum(row["ok"] for row in rows)
    authorized = sum(ok for _, ok in access)
    return {
        "precision": round(retrieval_metric_value(data, "precision5"), 4),
        "recall": round(retrieval_metric_value(data, "recall5"), 4),
        "answer_accuracy": round(correct / len(rows), 4) if rows else None,
        "authorization_accuracy": (
            round(authorized / len(access), 4) if access else None
        ),
        "average_response_time_seconds": (
            round(sum(row["secs"] for row in rows) / len(rows), 2)
            if rows else None
        ),
    }


def retrieval_metric_value(data, metric):
    weighted = count = 0
    for label in RETRIEVAL_SETS:
        result = data["retrieval"].get(label)
        if not result:
            continue
        size = result.get("count", 1)
        value = result.get(metric)
        if value is None:
            value = result["hit5"] / 5 if metric == "precision5" else result["hit5"]
        weighted += value * size
        count += size
    return weighted / count if count else 0.0


def retrieval_metric(data, metric):
    value = retrieval_metric_value(data, metric)
    return f"{value:.1%}" if value else "N/A"


def answer_accuracy(data):
    rows = data.get("rows", [])
    if not rows:
        return "N/A"
    passed = sum(row["ok"] for row in rows)
    return f"{passed}/{len(rows)} ({passed / len(rows):.1%})"


def authorization_accuracy(data):
    checks = data.get("access", [])
    if not checks:
        return "N/A"
    passed = sum(ok for _, ok in checks)
    return f"{passed}/{len(checks)} ({passed / len(checks):.1%})"


def average_response_time(data):
    rows = data.get("rows", [])
    if not rows:
        return "N/A"
    return f"{sum(row['secs'] for row in rows) / len(rows):.1f}s"


def main():
    parser = argparse.ArgumentParser(description="Run the chatbot evaluation suite.")
    parser.add_argument("--name", default="local", help="result file label")
    parser.add_argument(
        "--only",
        nargs="*",
        help="optional test groups to run, such as policy or study",
    )
    parser.add_argument(
        "--summary",
        nargs="*",
        help="show summaries for existing result labels without running tests",
    )
    args = parser.parse_args()
    if args.summary is not None:
        summary(*args.summary)
    else:
        run_all(args.name, args.only)


if __name__ == "__main__":
    main()