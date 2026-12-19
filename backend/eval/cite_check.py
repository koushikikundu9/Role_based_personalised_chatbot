import json
import random
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent


def pairs(name):
    rows = json.loads((OUT / f"results_{name}.json").read_text(encoding="utf-8"))["rows"]
    found = []
    for row in rows:
        if "Sources:" not in row["out"]:
            continue
        body, listing = row["out"].split("Sources:", 1)
        sources = dict(re.findall(r"(?m)^\s*\[(E\d+)\]\s*(.+)$", listing))
        for line in body.splitlines():
            for label in dict.fromkeys(re.findall(r"\[(E\d+)\]", line)):
                found.append((row["q"], line.strip(" -*"), label, sources.get(label, "NOT LISTED")))
    return found


def make(name, n=20):
    found = pairs(name)
    random.seed(1)                                   # same sample every time
    chosen = random.sample(found, min(n, len(found)))
    text = ""
    for i, (q, claim, label, source) in enumerate(chosen, 1):
        text += (f"{i}. Question: {q}\n   Statement: {claim}\n   Cites [{label}]: {source}\n"
                 f"   Correct document and page? (y/n): \n   Passage supports the statement? (y/n): \n\n")
    (OUT / f"citations_{name}.txt").write_text(text, encoding="utf-8")
    print(f"Wrote {len(chosen)} of {len(found)} citations to eval/citations_{name}.txt")


def score(name):
    text = (OUT / f"citations_{name}.txt").read_text(encoding="utf-8")
    doc = re.findall(r"Correct document and page\? \(y/n\):[ \t]*(\S*)", text)
    sup = re.findall(r"Passage supports the statement\? \(y/n\):[ \t]*(\S*)", text)
    done = [(d.lower(), s.lower()) for d, s in zip(doc, sup) if d and s]
    good = sum(d == "y" and s == "y" for d, s in done)
    print(f"Citation accuracy: {good}/{len(done)} = {good / max(len(done), 1):.0%} (checked {len(done)} of {len(doc)})")


if __name__ == "__main__":
    {"make": make, "score": score}[sys.argv[1]](sys.argv[2])