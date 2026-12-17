from pathlib import Path
import os

_TESS = Path(r"C:\Program Files\Tesseract-OCR")          # default Windows install folder
if _TESS.exists():
    os.environ["PATH"] += os.pathsep + str(_TESS)
    os.environ.setdefault("TESSDATA_PREFIX", str(_TESS / "tessdata"))
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"                       # files you download by hand: syllabus, notes, past papers
PDF_DIR = DATA / "pdf_files"
DATA.mkdir(exist_ok=True)

SITE = "https://stcet.ac.in/"
USER_AGENT = "STCET-chatbot-student-project"

PDFS_JSON      = DATA / "pdfs.json"
DOCUMENTS_JSON = DATA / "documents.json"
OCR_JSON       = DATA / "documents_ocr.json"
CLEAN_JSON     = DATA / "documents_clean.json"
UPLOADS_JSON   = DATA / "uploads.json"
MANIFEST       = DATA / "access_manifest.json"
PAPER_FILE     = DATA / "past_papers.json"
DB_PATH        = DATA / "chroma_db"

NAME = "stcet_bge"
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
NOTES_MIN, SYLLABUS_MIN, PAPER_MIN = 0.2, 0.1, 0.1
MIN_SCORE, TOP_K, GROUND_MIN = 0.005, 8, 0.5