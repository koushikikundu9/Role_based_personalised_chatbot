import hashlib, json, re, unicodedata
from collections import Counter
from app.config import CLEAN_JSON, OCR_JSON

def clean_page(text):
    # Handle pages where OCR or PDF extraction returns None
    if text is None:
        return ""

    text = str(text)

    # Normalize Unicode and fix odd characters
    text = unicodedata.normalize("NFKC", text).replace("Ɵ", "ti")

    # Rejoin words split across lines by hyphens
    text = re.sub(r"([a-z])-\n\s*([a-z])", r"\1\2", text)

    lines = []

    for line in text.splitlines():
        line = " ".join(line.split())

        if not line:
            continue

        solid = line.replace(" ", "")

        # Avoid division by zero
        if not solid:
            continue

        useful = sum(c.isalnum() for c in solid) / len(solid)

        if useful >= 0.4:
            lines.append(line)

    return "\n".join(lines)


def category(d):
    s = (d["title"] + " " + d["url"]).lower()
    rules = [
        ("newsletter",    r"bits & bytes|darpan|newsletter|news_letter|/nl[-_]|volume"),
        ("calendar",      r"calend[ae]r|makaut\.pdf|/even-2025-26\.pdf"),
        ("routine",       r"routine|time.?table"),
        ("accreditation", r"\bnba\b|nirf|\beoa|\bloa|affiliation"),
        ("report",        r"report|disclosure|accounts"),
        ("policy",        r"policy|regulation|anti.ragging"),
        ("notice",        r"notice"),
        ("admission",     r"admission|brochure|programme offered"),
        ("syllabus",      r"syllabus|curriculum"),
        ("paper",         r"question paper|previous year|prev.?yr|\bpyq\b|past paper"),
    ]
    return next((name for name, p in rules if re.search(p, s)), "other")

def clean_all():
    """documents_ocr.json -> clean text, drop duplicates, add a category -> documents_clean.json."""
    docs = json.loads(OCR_JSON.read_text(encoding="utf-8"))
    cleaned, seen, duplicates, empty = [], set(), 0, 0
    for d in docs:
        pages = [clean_page(t) for t in d["pages"]]       # page numbers stay the same
        body = " ".join(pages).strip()
        if not body:
            empty += 1
            continue
        key = hashlib.sha1(" ".join(body.lower().split()).encode()).hexdigest()
        if key in seen:                                   # identical text already kept
            duplicates += 1
            continue
        seen.add(key)
        year = re.search(r"/uploads/(\d{4})/", d["url"])
        cleaned.append({**d, "pages": pages, "category": category(d),
                        "upload_year": int(year.group(1)) if year else None})
    CLEAN_JSON.write_text(json.dumps(cleaned, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Kept:", len(cleaned), "| Duplicates:", duplicates, "| Empty:", empty)
    print(Counter(d["category"] for d in cleaned))

if __name__ == "__main__":
    clean_all()