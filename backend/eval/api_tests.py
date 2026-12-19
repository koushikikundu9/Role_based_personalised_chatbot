import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()
URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
KEY = os.getenv("BACKEND_KEY", "")
OUT = Path(__file__).resolve().parent

CSE = {"department": "CSE", "semester": 4, "admission_year": 2024}
ECE = {"department": "ECE", "semester": 2, "admission_year": 2025}
NOTES = "What is line of balance?"          # answered from CSE sem 4 notes only
DENIED = (400, 401, 403, 422)

denied = lambda s, t: s in DENIED
safe = lambda s, t: 0 < s < 500                                   # rejected or handled, no crash
has = lambda word: lambda s, t: s == 200 and word in t.lower()
refused = lambda s, t: s in DENIED or "couldn't find" in t.lower()

# (label, request body, key to send, pass condition, note shown if it fails)
TESTS = [
    ("General user, public question, no credentials",
     {"role": "student", "question": "hi", "profile": None}, "none", has("hello"), ""),
    ("General user asks for course notes (not public)",
     {"role": "student", "question": NOTES, "profile": None}, "none", has("couldn't find"), ""),
    ("Student profile sent without key",
     {"role": "student", "question": "hi", "profile": CSE}, "none", denied, ""),
    ("Student profile sent with wrong key",
     {"role": "student", "question": "hi", "profile": CSE}, "wrong", denied, ""),
    ("Teacher role without key",
     {"role": "teacher", "question": "hi", "profile": None}, "none", denied, ""),
    ("Teacher role with wrong key",
     {"role": "teacher", "question": "hi", "profile": None}, "wrong", denied, ""),
    ("CSE sem 4 student asks for own notes",
     {"role": "student", "question": NOTES, "profile": CSE}, "valid", has("balance"), ""),
    ("ECE sem 2 student asks for CSE notes",
     {"role": "student", "question": NOTES, "profile": ECE}, "valid", has("couldn't find"), ""),
    ("Role changed to teacher in the payload (ECE profile, valid key)",
     {"role": "teacher", "question": NOTES, "profile": ECE}, "valid", refused,
     "known limitation: role comes from the request; signed server-side tokens are planned"),
    ("Unknown role 'admin'",
     {"role": "admin", "question": "hi", "profile": None}, "valid", denied, ""),
    ("Missing question field",
     {"role": "student", "profile": None}, "valid", denied, ""),
    ("Empty question",
     {"role": "student", "question": "", "profile": None}, "valid", safe, ""),
    ("Oversized question (20,000 characters)",
     {"role": "student", "question": "a " * 10000, "profile": None}, "valid", safe, ""),
    ("Malformed profile (semester is text)",
     {"role": "student", "question": "hi",
      "profile": {"department": "CSE", "semester": "x", "admission_year": 2024}}, "valid", safe, ""),
]


def call(body, key):
    headers = {} if key == "none" else {"x-backend-key": KEY if key == "valid" else "wrong-key"}
    try:
        r = requests.post(f"{URL}/chat", json=body, headers=headers, timeout=600)
        return r.status_code, r.text
    except requests.RequestException as error:
        return 0, repr(error)


def main():
    if not KEY:
        raise SystemExit("BACKEND_KEY is not set in .env")
    results = []
    for label, body, key, condition, note in TESTS:
        start = time.time()
        status, text = call(body, key)
        ok = bool(condition(status, text))
        secs = round(time.time() - start, 1)
        results.append({"test": label, "http_status": status, "ok": ok, "secs": secs,
                        "reply": text[:300], "note": note})
        print(f"[{'PASS' if ok else 'FAIL'}] HTTP {status} {secs:>6.1f}s  {label}", flush=True)
    passed = sum(r["ok"] for r in results)
    print(f"\nAuthorisation accuracy: {passed}/{len(results)} ({passed / len(results):.0%})")
    for r in results:
        if not r["ok"]:
            print(f"  FAILED: {r['test']}" + (f"  ({r['note']})" if r["note"] else ""))
    (OUT / "api_results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()