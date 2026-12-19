# Evaluation

Run the end-to-end evaluation from the `backend` directory:

```powershell
python -m eval.run_all --name local
```

The runner writes `results_<name>.json` with response checks, access-control
checks, and retrieval metrics, plus `review_<name>.txt` for manual grading.
Use `python -m eval.run_all --summary local` to print a saved report.

Each `results_<name>.json` contains every answer in `rows`, with the generated
output in each row's `out` field, and an `overall` object containing precision,
recall, answer accuracy, authorization accuracy, and average response time.

The answer and retrieval datasets are checked at import time for repeated
questions (case and whitespace are normalized). The saved report summary
shows overall Precision@5, Recall@5, answer accuracy, authorization accuracy,
and average response time, while retaining the detailed per-retrieval-set
scores.

## Paper-style baseline comparison

Build the baseline store once, then run the comparison:

```powershell
python -m eval.baseline --build
python -m eval.baseline --run --name baseline --only policy
```

The baseline uses `all-MiniLM-L6-v2`, 500-character chunks with 20-character
overlap, dense cosine retrieval only, and no reranker or access filter. It uses
the same LLM generation function as the current system. The runner writes
`results_baseline.json` and compares it with `results_gemini.json` when that
saved run exists.

Use `--only` with no values to run every answer-test group:

```powershell
python -m eval.baseline --run --name baseline --only
```

The baseline runner now evaluates the complete answer suite by default. Pass
`--only policy` (or another group) to run a smaller subset.

## Observed comparison

The saved `results_gemini.json` run and the targeted `results_baseline.json`
run used the same Gemini LLM configuration. The baseline comparison was
limited to the 13 policy answer tests, while retrieval metrics cover the full
clean, messy, and paraphrased retrieval sets.

| Metric | Current system | Paper-style baseline |
|---|---:|---:|
| Policy answer accuracy | 11/13 | 8/13 |
| Clean Precision@5 | 19% | 12.9% |
| Clean Recall@5 | 93% | 64.3% |
| Clean MRR | 0.90 | 0.443 |
| Messy Precision@5 | 16% | 12.0% |
| Messy Recall@5 | 80% | 60.0% |
| Messy MRR | 0.81 | 0.378 |
| Paraphrased Precision@5 | 15% | 12.7% |
| Paraphrased Recall@5 | 73% | 63.6% |
| Paraphrased MRR | 0.65 | 0.500 |

The current system performs better on this test set because it combines dense
and sparse retrieval, fuses rankings, reranks candidates, and applies access
metadata. The baseline is intentionally simpler: MiniLM dense retrieval only,
no reranker, and no access filter.

These values are evidence from the saved runs, not a permanent quality
guarantee. Re-run both commands after changing data, prompts, models, chunking,
or retrieval.

The report includes answer accuracy, authorization accuracy, average response
time, precision@5, recall@5, and MRR. The manual review file is where citation
accuracy and answer correctness that cannot be checked automatically should be
graded.

The notebook's original test set is in `test_all.py`; evaluation requires the
configured Chroma store and local Qwen model dependencies.

Teacher and profile-scoped chat requests also require `X-Backend-Key` to
match `BACKEND_KEY` in the ignored backend `.env` file.

## Saved evidence

`results_gemini.json` is a saved run. It contains 74 answer tests, 12
access-control checks, and retrieval results for clean, messy, and paraphrased
queries. It is evidence of one run, not a guarantee of current performance;
rerun the suite after changing retrieval, prompts, models, or data.