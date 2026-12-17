import hashlib, json, re
from collections import Counter
from urllib.parse import urlparse
import chromadb
from sentence_transformers import SentenceTransformer
from app.config import CLEAN_JSON, DB_PATH, EMBED_MODEL, MANIFEST, NAME, UPLOADS_JSON

TARGET = 380     # tokens: normal chunk size
MAX = 430        # hard limit, leaves room for the question in the reranker
OVERLAP = 60     # about 15%
ACCESS_LEVELS = {"all", "teacher"}
PUBLIC_HOSTS = {"stcet.ac.in", "stcet.b-cdn.net"}

_model = None
def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBED_MODEL)
    return _model

def n_tokens(text):
    return len(get_model().tokenizer.encode(text, add_special_tokens=False))

def default_row(d):
    public = urlparse(d["url"]).netloc in PUBLIC_HOSTS
    return {"doc_id": hashlib.sha1(d["url"].encode()).hexdigest()[:12],
            "title": d["title"], "source": "website" if public else "upload",
            "access": "all" if public else "teacher",
            "department": "all", "semester": "all",
            "subject": None, "uploaded_by": None}

# ---- 1. break text into whole units (sentences or lines) ----
def clean_title(title):
    return title.split(" - St. Thomas")[0].strip()

def strip_letterhead(text, title):
    if "notice" in title.lower():
        match = re.search(r"\bNOTICE\b", text)
        if match:
            found = re.search(r"Date\s*:\s*([\d./-]+)", text[:match.start()])
            issued = f"Issued: {found.group(1)}.\n" if found else ""
            return issued + text[match.end():]
    return text

def split_units(text):
    lines = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if not line:
            continue
        if lines and line[0].islower() and not lines[-1].endswith((".", "!", "?", ":")):   # a wrapped sentence
            lines[-1] += " " + line
        else:
            lines.append(line)
    units = []
    for line in lines:
        units += re.split(r"(?<=[.!?])\s+(?=[A-Z(•])", line)
    return [u for u in units if u]

def fit(unit, limit):
    """Cut by words only if a single unit is longer than a whole chunk."""
    if n_tokens(unit) <= limit:
        return [unit]
    words = unit.split()
    if len(words) < 2:                      # one huge word, e.g. OCR noise
        half = len(unit) // 2
        return fit(unit[:half], limit) + fit(unit[half:], limit)
    half = len(words) // 2
    return fit(" ".join(words[:half]), limit) + fit(" ".join(words[half:]), limit)

# ---- 2. pack whole units into chunks ----
def pack(items, header, overlap=OVERLAP):
    """items = [(text, page)]. Returns [(chunk_text, first_page, last_page)]."""
    room = MAX - n_tokens(header)
    goal = TARGET - n_tokens(header)
    pieces = [(p, n_tokens(p), page) for text, page in items for p in fit(text, room)]

    groups, current, size, fresh = [], [], 0, 0
    for piece in pieces:
        if fresh and (size + piece[1] > room or size >= goal):
            groups.append((current, fresh))
            tail, tail_size = [], 0          # repeat the last whole units
            for old in reversed(current):
                if tail_size + old[1] > overlap:
                    break
                tail.insert(0, old)
                tail_size += old[1]
            current, size, fresh = tail, tail_size, 0
        while current and size + piece[1] > room:   # drop overlap if too big
            size -= current.pop(0)[1]
        current.append(piece)
        size += piece[1]
        fresh += 1
    if fresh:
        new = current[-fresh:]               # join a very small final piece to the previous chunk if it fits
        extra = sum(p[1] for p in new)
        if groups and extra < 100 and sum(p[1] for p in groups[-1][0]) + extra <= room:
            groups[-1] = (groups[-1][0] + new, groups[-1][1] + fresh)
        else:
            groups.append((current, fresh))
    return [(header + "\n".join(p[0] for p in g), g[0][2], g[-1][2]) for g, _ in groups]

def academic_year(title, url):
    name = title + " " + url.split("/")[-1]
    m = re.search(r"20(\d\d)\s*[-–_]+\s*(?:20)?(\d\d)(?!\d)", name)
    if m and int(m.group(2)) == int(m.group(1)) + 1:
        return f"20{m.group(1)}-{m.group(2)}"
    return "unknown"

# ---- 3. build the chunks ----
def make_chunks(docs):
    ids, texts, metadatas, seen = [], [], [], set()

    def add(chunk, first, last, title, d, kind):
        key = (d["url"], chunk)
        if key in seen:
            return
        seen.add(key)
        ids.append(str(len(ids)))
        texts.append(chunk)
        metadatas.append({"title": title, "url": d["url"], "page": first, "page_end": last, "type": kind,
                          "category": d.get("category", "other"),
                          "academic_year": academic_year(title, d["url"]),
                          "upload_year": d.get("upload_year") or 0})

    for d in docs:
        title = clean_title(d["title"]) or d["url"].split("/")[-1]
        category = d.get("category", "other")
        header = f"Document: {title} ({category})\n"
        body = d.get("body_pages", {})
        items = [(u, number) for number, page in enumerate(d["pages"], 1)
                 for u in split_units(strip_letterhead(body.get(str(number), page), title))]
        # routines, calendars and papers stay page by page; other text may cross pages
        if category in ("routine", "calendar", "paper"):
            groups = [[x for x in items if x[1] == n] for n in sorted({page for _, page in items})]
        else:
            groups = [items]
        for group in groups:
            for chunk, first, last in pack(group, header):
                add(chunk, first, last, title, d, "text")
        for t in d.get("tables", []):          # tables: whole rows only, each row already carries its column names
            rows = [(r, t["page"]) for r in t.get("records", [])]
            table_header = header + f"Table on page {t['page']}: {t.get('caption', '')[:200]}\n"
            for chunk, first, last in pack(rows, table_header, overlap=0):
                add(chunk, first, last, title, d, "table")
    return ids, texts, metadatas

def build():
    """documents_clean.json + uploads.json -> access manifest -> chunks -> ChromaDB."""
    assert CLEAN_JSON.exists(), "documents_clean.json is missing: run `python -m ingest.clean` first"
    docs = json.loads(CLEAN_JSON.read_text(encoding="utf-8"))
    if UPLOADS_JSON.exists():
        docs += json.loads(UPLOADS_JSON.read_text(encoding="utf-8"))

    # ---- access manifest: one row per document ----
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    new_urls = [d["url"] for d in docs if d["url"] not in manifest]
    for d in docs:
        manifest.setdefault(d["url"], default_row(d))        # website documents are public
    bad = [u for u, r in manifest.items() if r["access"] not in ACCESS_LEVELS]
    assert not bad, f"Invalid access value for: {bad[:3]}"
    MANIFEST.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print("Manifest:", len(manifest), "| new website documents set to public:", len(new_urls))

    ids, texts, metadatas = make_chunks(docs)
    assert texts, "No text found in the documents"
    sizes = sorted(n_tokens(t) for t in texts)
    print("Documents:", len(docs), "| Chunks:", len(texts), "| Tokens: median", sizes[len(sizes) // 2], "max", sizes[-1])

    # ---- embed and store (only if the text changed; the fingerprint ignores access labels) ----
    client = chromadb.PersistentClient(path=str(DB_PATH))
    fingerprint = hashlib.sha1(json.dumps([EMBED_MODEL, texts, metadatas], sort_keys=True).encode()).hexdigest()
    try:
        collection = client.get_collection(NAME)
    except Exception:
        collection = None
    if (collection is not None and (collection.metadata or {}).get("fingerprint") == fingerprint
            and collection.count() == len(texts)):
        print("Vector store is already up to date.")
    else:
        if collection is not None:
            client.delete_collection(NAME)
        collection = client.create_collection(NAME, metadata={"hnsw:space": "cosine", "fingerprint": fingerprint})
        vectors = get_model().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=True)
        for start in range(0, len(texts), 500):
            end = start + 500
            collection.add(ids=ids[start:end], embeddings=vectors[start:end].tolist(),
                           documents=texts[start:end], metadatas=metadatas[start:end])
    print("Stored in ChromaDB:", collection.count())

    # ---- sync access labels onto every chunk (cheap, no re-embedding) ----
    data = collection.get(include=["metadatas"])
    ids_all, metas_all, hidden = [], [], 0
    for i, m in zip(data["ids"], data["metadatas"]):
        row = manifest.get(m["url"])
        if row is None:                       # unknown document: fail closed
            hidden += 1
            row = {"access": "teacher"}
        extra = {k: v for k, v in row.items() if v is not None and k != "title"}
        ids_all.append(i)
        metas_all.append({**m, **extra})
    for s in range(0, len(ids_all), 1000):
        collection.update(ids=ids_all[s:s + 1000], metadatas=metas_all[s:s + 1000])
    print("Access synced:", dict(Counter(m["access"] for m in metas_all)), "| hidden because not in manifest:", hidden)
    return collection

if __name__ == "__main__":
    build()