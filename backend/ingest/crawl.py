import base64, json, time
from urllib.parse import parse_qs, urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from app.config import PDFS_JSON, SITE, USER_AGENT

MAX_PAGES = 1000
SKIP = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".zip", ".mp4",
        ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx")

def pdf_url(link):
    parsed = urlparse(link)
    q = parse_qs(parsed.query)
    if "pdfemb-data" in q:
        try:
            data = q["pdfemb-data"][0]
            data += "=" * (-len(data) % 4)
            return json.loads(base64.b64decode(data))["url"]
        except (ValueError, KeyError):
            return None
    return link if parsed.path.lower().endswith(".pdf") else None

def crawl():
    """Walk the college site and save every PDF link to data/pdfs.json."""
    pdfs = json.loads(PDFS_JSON.read_text(encoding="utf-8")) if PDFS_JSON.exists() else {}   # keep what we already found
    save = lambda: PDFS_JSON.write_text(json.dumps(pdfs, indent=2), encoding="utf-8")
    host = urlparse(SITE).netloc
    queue, queued, failed, visited = [SITE], {SITE}, [], 0
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    while queue and visited < MAX_PAGES:
        url = queue.pop(0)
        visited += 1
        try:
            time.sleep(1)
            r = session.get(url, timeout=20)
            r.raise_for_status()
        except requests.RequestException as error:
            failed.append((url, str(error)))
            continue
        if "text/html" not in r.headers.get("Content-Type", ""):
            continue

        soup = BeautifulSoup(r.text, "html.parser")
        page_title = soup.title.get_text(strip=True) if soup.title else ""

        for tag in soup.find_all(["a", "iframe"]):
            raw = tag.get("href") or tag.get("src")
            if not raw:
                continue
            link = urljoin(url, raw.strip()).split("#")[0]
            pdf = pdf_url(link)
            if pdf:
                text = tag.get_text(strip=True) or tag.get("title", "")
                title = page_title if tag.name == "iframe" else text
                pdfs.setdefault(pdf, {"title": title, "found_on": url})
                continue
            p = urlparse(link)
            if (tag.name == "a" and p.netloc == host and not p.query
                    and not p.path.lower().endswith(SKIP)
                    and not any(x in p.path for x in ("/wp-", "/cdn-cgi/", "/feed"))
                    and link not in queued):
                queue.append(link)
                queued.add(link)

        if visited % 25 == 0:
            print("Visited:", visited, "| Waiting:", len(queue), "| PDFs:", len(pdfs))
            save()

    save()
    print(f"Done. Visited: {visited} | Not visited: {len(queue)} | PDFs: {len(pdfs)} | Failed: {len(failed)}")

if __name__ == "__main__":
    crawl()