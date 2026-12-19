import re
import sys
from pathlib import Path

HERE = Path(__file__).parent


def grades(name):
    text = (HERE / f"review_{name}.txt").read_text(encoding="utf-8")
    found = re.findall(r"Your grade \(correct / partial / wrong\):[ \t]*(\S*)", text)
    return [g.lower() for g in found if g]


for name in sys.argv[1:]:
    g = grades(name)
    if not g:
        print(f"{name}: no grades found")
        continue
    c, p, w = g.count("correct"), g.count("partial"), g.count("wrong")
    n = len(g)
    print(f"{name}: graded {n} | correct {c}, partial {p}, wrong {w}")
    print(f"  strict (correct only): {c / n:.1%}")
    print(f"  lenient (correct + partial): {(c + p) / n:.1%}")