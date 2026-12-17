"""Tiny JSON file database used ONLY while the FastAPI + PostgreSQL backend does not exist.
Delete this file once the real backend is connected."""
import datetime
import hashlib
import hmac
import json
import os
import pathlib
import threading
import uuid

BASE = pathlib.Path(__file__).resolve().parent.parent
DATA = pathlib.Path(os.getenv("CAMPUS_DATA_DIR", BASE / "data"))
FILE = DATA / "store.json"
_lock = threading.Lock()

def hash_password(pw, salt=None):
    salt = salt or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 120_000).hex()
    return f"{salt}${h}"

def check_password(pw, stored):
    salt, h = stored.split("$")
    return hmac.compare_digest(hash_password(pw, salt).split("$")[1], h)

def new_id():
    return uuid.uuid4().hex[:8]

def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

def _user(name, email, role, pw, **extra):
    return {"name": name, "email": email, "role": role, "password": hash_password(pw), "created": now(), **extra}

def _seed():
    """Demo data created on first run only."""
    users = {
        "admin@college.edu": _user("Administrator", "admin@college.edu", "admin", "admin123"),
        "roy@college.edu": _user("Dr. Roy", "roy@college.edu", "teacher", "teacher123"),
        "arjun@college.edu": _user("Arjun Sen", "arjun@college.edu", "student", "student123",
                                   dept="CSE", year=3, sem=5, section="A"),
    }
    quiz = {"id": "q0000001", "class_id": "c0000001", "teacher": "roy@college.edu", "title": "Machine Learning Basics",
            "created": now(), "questions": [
                {"q": "Which type of learning uses labelled data?",
                 "opts": ["Supervised learning", "Unsupervised learning", "Reinforcement learning", "None of these"], "ans": 0},
                {"q": "Which algorithm is commonly used for classification?",
                 "opts": ["Linear regression", "Logistic regression", "K-means", "PCA"], "ans": 1},
                {"q": "What does overfitting mean?",
                 "opts": ["Good on training data but poor on new data", "The model is too simple", "The model has no data", "Training is too fast"], "ans": 0}]}
    return {"users": users, "classes": [{"id": "c0000001", "teacher": "roy@college.edu", "dept": "CSE", "sem": 5,
                                         "section": "A", "subject": "Machine Learning"}],
            "documents": [], "quizzes": [quiz], "attempts": []}

def _write(data):
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(FILE)

def load():
    with _lock:
        if not FILE.exists():
            data = _seed()
            _write(data)
            return data
        return json.loads(FILE.read_text(encoding="utf-8"))

def save(data):
    with _lock:
        _write(data)
