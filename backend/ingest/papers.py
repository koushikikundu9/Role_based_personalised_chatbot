import json, re
from app.config import PAPER_FILE

DIG   = str.maketrans("SsOolI", "550011")                                             # digits misread as letters
MARK  = re.compile(r"[\[\(\{]\s*([0-9SsOo]{1,2})\s*[\]\)\}]")                          # [5]  (5)  {5]  [S]
SPLIT = re.compile(r"\d{1,3}(?:\s*\+\s*\d{1,3})+")                                     # 4+3+2+6: one question's marks by sub-part
HEAD  = re.compile(r"(\d+)\s*[xX×*]\s*(\d+)")                                          # "[15 x 3 = 45]": marks per question x number to answer
START = re.compile(r"(?m)^\W{0,3}(?:\d{1,2}[\.\,\)]\s*(?=[A-Za-z(])|(?:\d{1,2}|[A-Za-z£¥]\.?)\s+(?=[A-Z(]))")   # "8. List", "10, Define", "J Explain"
NOISE = re.compile(r"(?i)answer\s+\w+\s+\w+\s+of the following.*|https?://\S+|\(?(?:very )?(?:short|long) answer type questions?\)?")
LEAD  = re.compile(r"[\W_\d]*[A-Za-z]?[\W_]*")                                         # leftover numbering: "8.", "(a)", "J", "£"

def tidy(t):
    w = re.sub(r"https?://\S+|[\[\]]", " ", t).split()
    while w and LEAD.fullmatch(w[0]): w.pop(0)
    while w and len(re.sub(r"[\W_]", "", w[-1])) <= 1: w.pop()
    return " ".join(w)

def tag_parts(body):                       # scanned papers: every marks tag ends one part
    out = []
    for line in body.splitlines():
        line = NOISE.sub("", line).strip()
        if len(re.sub(r"\W", "", line)) <= 3: continue
        tags = [m for m in MARK.finditer(line) if not re.match(r"\s+[a-z]", line[m.end():])]   # "three (3} page frames" is not a mark
        if not tags:
            if out: out[-1][1] += " " + line
            continue
        pos = 0
        for m in tags: out.append([int(m[1].translate(DIG)), line[pos:m.start()]]); pos = m.end()
        if len(line[pos:].strip()) > 12: out[-1][1] += " " + line[pos:]
    return out

def start_parts(body, M):                  # text-layer papers: each question starts on a line like "7. Explain ..."
    spots = [(m.start(), m.end()) for m in START.finditer(body)]
    out = []
    for (_, e), end in zip(spots, [s for s, _ in spots[1:]] + [len(body)]):
        t = NOISE.sub("", body[e:end]); s = SPLIT.search(t)
        out.append([M or (sum(map(int, re.findall(r"\d+", s[0]))) if s else 0), SPLIT.sub(" ", t)])
    return out

def group_questions(parts, M):             # parts that add up to M marks form one question (no M: each part is a question)
    qs, cum = [], 0
    for mk, t in parts:
        if not qs or not M or cum >= M: qs.append([]); cum = 0
        qs[-1].append((mk, t)); cum += mk
    return qs

def parse_paper(pages, year):
    text = re.split(r"(?i)end\s+of\s+paper", "\n".join(pages))[0]
    sec, rows, issues, q, planned, known = re.split(r"(?i)group\s*[-–—_]?\s*([ABC8])\b", text), [], [], 0, 0, True
    for g, body in zip(sec[1::2], sec[2::2]):
        g = g.upper().replace("8", "B")
        h = HEAD.search(body[:250]); M, N = (int(h[1]), int(h[2])) if h else (None, None)
        known &= bool(h); planned += M * N if h else 0
        if g == "A":                       # objective block, kept whole
            q += 1; rows.append(dict(year=year, group=g, q=q, part="", marks=M * N if h else 0, text=" ".join(NOISE.sub("", body).split()))); continue
        qs = group_questions(tag_parts(body) or start_parts(body, M), M)
        tot = [sum(mk for mk, _ in qi) for qi in qs]
        if not qs: issues.append(f"Group {g}: no questions found")
        elif len(set(tot)) > 1 or not tot[0] or (M and tot[0] != M):
            issues.append(f"Group {g}: marks per question {tot}" + (f" (heading says {M})" if M else ""))
        if N and len(qs) < N: issues.append(f"Group {g}: found {len(qs)} questions, heading says answer {N}")
        for qi in qs:
            q += 1
            rows += [dict(year=year, group=g, q=q, part="abcde"[min(k, 4)], marks=mk, text=tidy(t)) for k, (mk, t) in enumerate(qi)]
    fm = re.search(r"(?i)full\s*marks\s*[:\-]?\s*(\d+)", text)
    if fm and known and planned != int(fm[1]): issues.append(f"headings add up to {planned} marks, paper says {fm[1]}")
    if not rows: issues.append("no Group A/B/C found")
    return rows, issues

def review(rows, issues=()):               # use: review(*parse_paper(pages, 2025))
    for r in rows: print(f"{r['q']:>3} {r['part']:<2}{r['marks']:>3}  {r['text'][:90]}")
    print("\n" + ("\n".join("CHECK: " + i for i in issues) if issues else "all checks passed"))

def question_pages(rows, subject, year):   # one page per question, so each question becomes one chunk
    out = []
    for q in sorted({r["q"] for r in rows if r["group"] != "A"}):
        rs = [r for r in rows if r["q"] == q]
        out.append(f"{subject} question paper {year}, Group {rs[0]['group']}, Question {q} ({sum(r['marks'] for r in rs)} marks)\n"
                   + "\n".join(f"({r['part']}) {r['text']} [{r['marks']} marks]" for r in rs))
    return out

def paper_pages(page_sets, subject, year):   # the same paper read different ways; keep the most complete one that passes every check
    reads = [parse_paper(p, year) for p in page_sets]
    ok = [rows for rows, issues in reads if not issues]
    if not ok: raise ValueError("\n".join(f"reading {i + 1}: " + "; ".join(iss) for i, (_, iss) in enumerate(reads)))
    nq = lambda rows: len({r["q"] for r in rows})
    rows = max(ok, key=nq)                   # max keeps the first of equals, so the text layer wins ties
    if len({nq(r) for r in ok}) > 1: print("Note: the readings found different numbers of questions; kept the larger.")
    old = json.loads(PAPER_FILE.read_text(encoding="utf-8")) if PAPER_FILE.exists() else []
    PAPER_FILE.write_text(json.dumps([r for r in old if not (r["year"] == year and r.get("subject") == subject)]
                                     + [{**r, "subject": subject} for r in rows], indent=1), encoding="utf-8")
    return question_pages(rows, subject, year)