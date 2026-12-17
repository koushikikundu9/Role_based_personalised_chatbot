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


def run_all(name, only=None):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("name may contain only letters, numbers, underscores, and hyphens")
    started = perf_counter()
    print(f"Starting evaluation: {name}", flush=True)
    print("Phase 1/4: checking document access rules...", flush=True)
    access = access_results()
    print(
        f"Access checks complete: {sum(ok for _, ok in access)}/{len(access)} passed.",
        flush=True,
    )

    print(
        "Phase 2/4: evaluating retrieval quality. "
        "The first query may take longer while models load.",
        flush=True,
    )
    retrieval_results = retrieval_scores()
    print("Retrieval evaluation complete.", flush=True)

    selected_tests = TESTS + POLICY_TESTS + ACADEMIC_TESTS
    if only:
        selected_tests = [
            test for test in selected_tests if test[0] in only
        ]
    print(
        f"Phase 3/4: running {len(selected_tests)} chatbot tests...",
        flush=True,
    )
    rows = run_tests(selected_tests)
    retrieval._ranked.cache_clear()

    print("Phase 4/4: saving results...", flush=True)
    result_path = OUTPUT_DIR / f"results_{name}.json"
    review_path = OUTPUT_DIR / f"review_{name}.txt"
    result_path.write_text(
        json.dumps(
            {"rows": rows, "access": access, "retrieval": retrieval_results},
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
            rows = [
                row for row in data[name]["rows"] if row["group"] == group
            ]
            value = (
                f"{sum(row['ok'] for row in rows)}/{len(rows)}  "
                f"{sum(row['secs'] for row in rows) / len(rows):5.1f}s"
                if rows
                else "-"
            )
            line += value.rjust(22)
        print(line)
    print(
        f"{'Access control':<36}"
        + "".join(
            f"{sum(ok for _, ok in data[name]['access'])}/"
            f"{len(data[name]['access'])}".rjust(22)
            for name in names
        )
    )
    for label in ("Clean", "Messy", "Paraphrased"):
        print(
            f"{'Retrieval ' + label + ' (Hit@5, MRR)':<36}"
            + "".join(
                f"{data[name]['retrieval'][label]['hit5']:.0%}, "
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