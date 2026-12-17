import hashlib, json, re, time
import pymupdf, requests
from app.config import DOCUMENTS_JSON, OCR_JSON, PDFS_JSON, PDF_DIR, USER_AGENT

def download(url):
    """Download a PDF once; reuse the saved copy on later runs."""
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    path = PDF_DIR / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".pdf")
    if not path.exists():
        time.sleep(1)
        response = requests.get(url, timeout=60, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
        if b"%PDF" not in response.content[:1024]:
            raise ValueError("server did not return a PDF")
        path.write_bytes(response.content)
    return path

def cell(value):
    return " ".join(str(value or "").split())

def looks_like_data(row):
    values = [cell(v) for v in row if cell(v)]
    numbers = sum(bool(re.fullmatch(r"(?:Rs\.?\s*)?[\d.,%/:+\- ]+", v)) for v in values)
    return bool(values) and numbers >= len(values) / 2

def to_records(table):
    """One string per row, with column headings where they exist."""
    rows = table.extract()
    if not rows or len(rows[0]) < 2:
        return None
    external = table.header.external
    names, data = (table.header.names, rows) if external else (rows[0], rows[1:])
    headed = not looks_like_data(names)
    if not headed and not external:
        data = rows                             # first row is data: keep it
    names = [cell(n) for n in names]

    records, first = [], ""
    for row in data:
        values = [cell(v) for v in row]
        if row[0] is None:                      # merged cell: repeat value above
            values[0] = first
        first = values[0]
        if headed:
            record = "; ".join(f"{n}: {v}" if n else v for n, v in zip(names, values) if v)
        else:
            record = " | ".join(v for v in values if v)
        if record:
            records.append(record)
    if not records:
        return None
    return {"columns": names if headed else [], "records": records, "rows": rows}

def inside(word, box):
    """Is the centre of the word within the table's box?"""
    x = (word[0] + word[2]) / 2
    y = (word[1] + word[3]) / 2
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]

def complete(records, words):
    """True if the records contain at least 90% of the table's words."""
    wanted = [t for w in words for t in re.findall(r"\w+", w[4].lower())]
    have = set(re.findall(r"\w+", " ".join(records).lower()))
    return bool(wanted) and sum(t in have for t in wanted) / len(wanted) >= 0.9

def text_from_words(words):
    lines = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)      # block, line
    ordered = sorted(lines.values(), key=lambda ws: (round(ws[0][1]), ws[0][0]))
    return "\n".join(" ".join(w[4] for w in sorted(ws, key=lambda w: w[0])) for ws in ordered)

def read_page(page, number):
    words = page.get_text("words")
    tables, boxes = [], []
    try:
        for table in page.find_tables().tables:
            result = to_records(table)
            if not result:
                continue
            box = table.bbox
            in_table = [w for w in words if inside(w, box) and not any(inside(w, b) for b in boxes)]
            if not complete(result["records"], in_table):
                continue                      # incomplete: leave it as text
            above = [w for w in words
                     if box[1] - 60 <= w[3] <= box[1] + 1
                     and box[0] <= (w[0] + w[2]) / 2 <= box[2]
                     and not any(inside(w, b) for b in boxes)]
            caption = cell(" ".join(w[4] for w in above))
            tables.append({"page": number, "caption": caption, **result})
            boxes.append(box)
    except Exception as error:
        print(f"  table error on page {number}: {error}")
        tables, boxes = [], []

    rest = [w for w in words if not any(inside(w, b) for b in boxes)]
    body = text_from_words(rest) if boxes else None
    return tables, body

def read_pdf(path):
    pages, tables, links, body_pages = [], [], [], {}
    with pymupdf.open(str(path)) as doc:
        for number, page in enumerate(doc, 1):
            pages.append(page.get_text(sort=True).strip())    # full text
            for link in page.get_links():
                if link.get("uri"):
                    links.append({"page": number, "url": link["uri"],
                                  "label": cell(page.get_textbox(link["from"]))})
            found, body = read_page(page, number)
            tables += found
            if body is not None:                  # text without the tables
                body_pages[str(number)] = body
    return pages, tables, links, body_pages

def extract_all():
    """pdfs.json -> download every PDF -> documents.json (text, tables, links)."""
    pdfs = json.loads(PDFS_JSON.read_text(encoding="utf-8"))
    documents, failed = [], []
    for number, (url, info) in enumerate(pdfs.items(), 1):
        print(f"{number}/{len(pdfs)} {url}")
        try:
            path = download(url)
            pages, tables, links, body_pages = read_pdf(path)
        except Exception as error:
            failed.append((url, str(error)))
            continue
        documents.append({"url": url, **info, "file": str(path), "pages": pages,
                          "tables": tables, "links": links, "body_pages": body_pages})
    DOCUMENTS_JSON.write_text(json.dumps(documents, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Read: {len(documents)} | Failed: {len(failed)} | Tables: {sum(len(d['tables']) for d in documents)}")
    for url, error in failed:
        print("FAILED", url, error)

def ocr_scanned():
    """documents.json -> OCR every page with almost no text -> documents_ocr.json."""
    docs = json.loads(DOCUMENTS_JSON.read_text(encoding="utf-8"))
    for number, d in enumerate(docs, 1):
        todo = [i for i, text in enumerate(d["pages"]) if len(text) < 50]
        if not todo:
            continue
        print(f"{number}/{len(docs)} {d['url']}")
        try:
            with pymupdf.open(d["file"]) as pdf:
                for i in todo:
                    page = pdf[i]
                    tp = page.get_textpage_ocr(language="eng", dpi=300, full=True)
                    d["pages"][i] = page.get_text(textpage=tp, sort=True).strip()
                    d.setdefault("ocr_pages", []).append(i + 1)
        except Exception as error:
            print("  FAILED:", error)
    OCR_JSON.write_text(json.dumps(docs, indent=2, ensure_ascii=False), encoding="utf-8")
    still = sum(any(len(t) < 50 for t in d["pages"]) for d in docs)
    print("OCR done. Documents still with little text:", still)

if __name__ == "__main__":
    extract_all()
    ocr_scanned()