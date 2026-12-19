import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent


def percentile(values, p):
    values = sorted(values)
    k = (len(values) - 1) * p
    low, high = int(k), min(int(k) + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (k - low)


for name in sys.argv[1:]:
    rows = json.loads((OUT / f"results_{name}.json").read_text(encoding="utf-8"))["rows"]
    rows = [r for r in rows if not r["out"].startswith("ERROR")]
    model = [r["secs"] for r in rows if r["secs"] > 0.5]       # answers that call the language model
    print(f"{name}: {len(rows)} requests, {len(rows) - len(model)} instant lookups")
    print(f"  model-answered n={len(model)}  mean {sum(model) / len(model):.1f}s  median {percentile(model, .5):.1f}s  "
          f"p95 {percentile(model, .95):.1f}s  max {max(model):.1f}s")