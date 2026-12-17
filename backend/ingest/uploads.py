import hashlib, json, os, re, subprocess, tempfile
from datetime import date
import pymupdf
from docx import Document
from app.config import MANIFEST, UPLOADS_JSON
from ingest.clean import category as detect_category, clean_page
from ingest.extract import read_pdf
from ingest.papers import paper_pages

def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

def ocr_psm(page, psm=4, dpi=300):         # OCR the rendered page image, ignoring the PDF's own text layer
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        name = f.name
    try:
        pix.save(name)
        return subprocess.run(["tesseract", name, "stdout", "--psm", str(psm), "-l", "eng"],
                        capture_output=True, text=True,
                        encoding="utf-8", errors="replace").stdout
    finally:
        os.remove(name)

def extract_file(path, force_ocr=False):
    path = str(path)
    if path.lower().endswith(".pdf"):
        pages, tables, _, body = read_pdf(path)
        with pymupdf.open(path) as pdf:
            for i, text in enumerate(pages):
                page = pdf[i]                                       # keep one page object
                if force_ocr:
                    pages[i] = ocr_psm(page)
                elif len(text) < 50:                                # scanned page
                    tp = page.get_textpage_ocr(language="eng", dpi=300, full=True)
                    pages[i] = page.get_text(textpage=tp, sort=True).strip()
    elif path.lower().endswith(".docx"):
        doc = Document(path)
        lines = [p.text for p in doc.paragraphs]
        lines += [" | ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows]
        pages, tables, body = ["\n".join(lines)], [], {}
    else:
        raise ValueError("Only PDF and DOCX files are supported")
    pages = [clean_page(p) for p in pages]
    if not any(pages):
        raise ValueError("No text found in the file")
    return pages, tables, body

def add_file(path, title, department, semester, subject,
             category=None, access="teacher", uploaded_by=None, year=None):
    """Read one file, save it to uploads.json and the access manifest. Run build_store afterwards."""
    if access not in {"all", "teacher"}:
        raise ValueError("access must be 'all' or 'teacher'")
    url = f"upload://{department}/{semester}/{subject}/{os.path.basename(str(path))}"
    guess = detect_category({"title": title, "url": url})
    if category is None: category = guess if guess != "other" else "notes"
    elif guess not in ("other", category): print(f"Note: the category checker says '{guess}'; using '{category}'")

    pages, tables, body = extract_file(path)
    if category == "paper":
        m = re.search(r"20\d\d", f"{title} {os.path.basename(str(path))}")
        year = year or (m and int(m[0]))
        if not year: raise ValueError("couldn't find the year; pass year=2025")
        pages = paper_pages([pages, extract_file(path, force_ocr=True)[0]], subject, year)
        tables, body = [], {}

    uploads = [d for d in load_json(UPLOADS_JSON, []) if d["url"] != url]
    uploads.append({"url": url, "title": title, "pages": pages, "tables": tables, "body_pages": body,
                    "category": category, "upload_year": date.today().year})
    manifest = load_json(MANIFEST, {})
    manifest[url] = {"doc_id": hashlib.sha1(url.encode()).hexdigest()[:12], "title": title, "source": "upload",
                     "access": access, "department": department, "semester": str(semester),
                     "subject": subject, "uploaded_by": uploaded_by}
    for target, data in ((MANIFEST, manifest), (UPLOADS_JSON, uploads)):
        target.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {title} [{category}]: {len(pages)} page(s), access={access}")
    return {"url": url, "category": category, "pages": len(pages)}