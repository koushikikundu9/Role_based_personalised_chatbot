# Evaluation

Run the end-to-end evaluation from the `backend` directory:

```powershell
python -m eval.run_all --name local
```

The runner writes `results_<name>.json` with response checks, access-control
checks, and retrieval metrics, plus `review_<name>.txt` for manual grading.
Use `python -m eval.run_all --summary local` to print a saved report.

The notebook's original test set is in `test_all.py`; evaluation requires the
configured Chroma store and local Qwen model dependencies.

Teacher and profile-scoped chat requests also require `X-Backend-Key` to
match `BACKEND_KEY` in the ignored backend `.env` file.