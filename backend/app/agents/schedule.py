import json, re
from datetime import date, datetime

from app import retrieval
from app.config import CLEAN_JSON

docs = json.loads(CLEAN_JSON.read_text(encoding="utf-8"))

#for routines
DEPTS = ["CSE", "IT", "ECE", "EE", "AIML"]          # add your other branches here
WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
         "sixth": 6, "seventh": 7, "eighth": 8}
NUM = r"([1-8]|first|second|third|fourth|fifth|sixth|seventh|eighth)"
SEM_A = re.compile(rf"\b{NUM}(?:st|nd|rd|th)?[\s-]*sem", re.I)       # 4th sem, fourth semester
SEM_B = re.compile(rf"\bsem(?:ester)?\s*(?:no\.?)?\s*{NUM}\b", re.I)  # sem 4, semester 4
YEAR = re.compile(rf"\b([1-4]|first|second|third|fourth)(?:st|nd|rd|th)?[\s-]*year", re.I)
MTECH = re.compile(r"m\.?\s?tech", re.I)

def to_num(x):
    return int(x) if x.isdigit() else WORDS[x.lower()]

def parse_routine_request(question, profile=None):
    """Returns (semesters, department or None, is_mtech, semester came from profile)."""
    p = profile or {}
    mtech = bool(MTECH.search(question))
    own = False
    m = SEM_A.search(question) or SEM_B.search(question)
    if m:
        sems = [to_num(m.group(1))]
    elif YEAR.search(question):
        n = to_num(YEAR.search(question).group(1))
        sems = [2 * n - 1, 2 * n]                    # 2nd year = sem 3 and 4
    elif p.get("semester") and not mtech:
        sems, own = [int(p["semester"])], True       # "my routine"
    else:
        sems = []
    dept = next((d for d in DEPTS
                 if re.search(rf"\b{d}\b", question, 0 if d == "IT" else re.I)), None)
    return sems, dept or p.get("department"), mtech, own

def session_of(url):
    """Session from names like '...-25-26-even_April.pdf'."""
    m = re.search(r"(\d\d)-(\d\d)[-_ ]*(even|odd)", url, re.I)
    if not m:
        return None
    even = m.group(3).lower() == "even"
    return {"label": f"{m.group(3).lower()} semester 20{m.group(1)}-{m.group(2)}",
            "end": 2000 + int(m.group(2)), "even": even}

def routine_files(role, profile=None):
    data = retrieval.get_collection().get(
        where={"$and": [{"category": "routine"}, retrieval.where_for(role, profile)]},
        include=["documents", "metadatas"])
    files = {}
    for text, m in zip(data["documents"], data["metadatas"]):
        digit = re.match(r"\d", m["title"])
        f = files.setdefault(m["url"], {
            "url": m["url"], "title": m["title"],
            "sem": int(digit.group()) if digit else None,
            "mtech": "mtech" in m["url"].lower(),
            "upload": m.get("upload_year") or 0,
            "session": session_of(m["url"]), "text": {}})
        f["text"][m["page"]] = f["text"].get(m["page"], "") + "\n" + text
    return list(files.values())

def expected_session(profile):
    """(even?, end year) of the student's own semester, from the profile."""
    try:
        sem, admit = int(profile["semester"]), int(profile["admission_year"])
    except (KeyError, TypeError, ValueError):
        return None
    start = admit + (sem - 1) // 2         # 2024 admission, sem 5 -> session 2026-27
    return sem % 2 == 0, start + 1

def newest(f):
    s = f["session"]
    return (s["end"] if s else 0, s["even"] if s else False, f["upload"])

def find_routine(question, role="student", profile=None):
    """Returns {"files": [...], "dept": ..., "message": text or None}."""
    if role not in retrieval.ALLOWED:
        raise ValueError("Unknown role")
    sems, dept, mtech, own = parse_routine_request(question, profile)
    expect = expected_session(profile) if own else None
    kind = "M.Tech " if mtech else ""
    files = [f for f in routine_files(role, profile) if f["mtech"] == mtech]
    available = ", ".join(map(str, sorted({f["sem"] for f in files if f["sem"]})))

    if not sems:
        return {"files": [], "dept": dept, "message":
                f"Which semester? For example '4th semester routine for CSE'. "
                f"{kind}Routines available for semesters: {available or 'none'}."}
    found = []
    for sem in sems:
        match = [f for f in files if f["sem"] == sem]
        if not match:
            continue
        pick = max(match, key=newest)
        if expect:                                   # the student's own session
            own_file = [f for f in match if f["session"] and
                        (f["session"]["even"], f["session"]["end"]) == expect]
            pick = own_file[0] if own_file else pick
            pick["current"] = bool(own_file)
        else:
            pick["current"] = None                   # unknown: not the student's own
        found.append(pick)
    if not found:
        wanted = " or ".join(map(str, sems))
        return {"files": [], "dept": dept, "message":
                f"I don't have a {kind}routine for semester {wanted} yet. "
                f"Available semesters: {available or 'none'}."}
    for f in found:
        f["pages"] = sorted(p for p, t in f["text"].items()
                            if dept and re.search(rf"\b{re.escape(dept)}\b", t))
    return {"files": found, "dept": dept, "message": None}

def show_routine(question, role="student", profile=None):
    r = find_routine(question, role, profile)
    if r["message"]:
        print(r["message"])
        return
    for f in r["files"]:
        s = f["session"]
        print(f["title"] + (f" ({s['label']})" if s else ""))
        if r["dept"]:
            if f["pages"] and len(f["pages"]) == len(f["text"]):
                print(f"{r['dept']} appears on every page; check the whole file.")
            elif f["pages"]:
                print(f"Pages for {r['dept']}:", ", ".join(map(str, f["pages"])))
            else:
                print(f"{r['dept']} not found in the text, check the whole file.")
        print(f["url"])
        if not s:                                    # session can't be read from the name
            print("Check the session printed on the routine; a newer one may apply.")
        elif f["current"] is False:
            print("Note: this isn't the routine for your current session. "
                  "The latest one for your semester isn't published yet; "
                  "check the notice board for updates.")
MONTHS = ("January|February|March|April|May|June|July|August|"
          "September|October|November|December")
DATE = rf"(\d{{1,2}})[^\d]{{0,6}}?\s({MONTHS}),?\s*(\d{{4}})"
CLOSED = re.compile(rf"closed from\D*?{DATE}\s*to\D*?{DATE}", re.I)

def add_facts(text):
    """Calculate holiday length in Python instead of leaving it to the model."""
    notes = []
    for g in CLOSED.findall(text):                   # every closure, not just the first
        try:
            start = datetime.strptime(" ".join(g[:3]).title(), "%d %B %Y")
            end = datetime.strptime(" ".join(g[3:]).title(), "%d %B %Y")
        except ValueError:                           # OCR produced an impossible date
            continue
        days = (end - start).days + 1
        if days >= 1:
            notes.append(f"Verified duration: {days} calendar days, "
                         f"from {start:%d %B %Y} to {end:%d %B %Y} inclusive.")
    return text + "\n" + "\n".join(notes) if notes else text
# ---- academic calendar: only the current one is loaded ----
ROW = re.compile(r"^\d{1,2} (.+?) (\d\d-\d\d-\d{4})"
                 r"(?: to (\d\d-\d\d-\d{4}))?$", re.M)

def to_date(s):
    return datetime.strptime(s, "%d-%m-%Y").date()

def calendar_session(d):
    """Session from the title or file name: 'Odd-2026', 'even-2025-26', ..."""
    s = d["title"] + " " + d["url"].split("/")[-1]
    term = re.search(r"(?<![a-z])(odd|even)(?![a-z])", s, re.I)
    if not term:
        return None
    even = term.group(1).lower() == "even"
    span, year = re.search(r"(?:20)?(\d\d)\s*[-–_]\s*(?:20)?(\d\d)(?!\d)", s), re.search(r"\b(20\d\d)\b", s)
    if span:   end = 2000 + int(span.group(2))                  # 2025-26 -> 2026
    elif year: end = int(year.group(1)) + (0 if even else 1)    # odd 2026 -> session 2026-27
    else:      return None
    return {"even": even, "end": end, "label": f"{'Even' if even else 'Odd'} Semester {end - 1}-{str(end)[2:]}"}

def read_events(d):
    events = []
    for name, a, b in ROW.findall("\n".join(d["pages"])):
        try:
            events.append({"name": name, "start": to_date(a), "end": to_date(b or a)})
        except ValueError:                                       # OCR produced an impossible date
            pass
    return events

def load_current_calendar(today=None):
    """Newest session that has started; if none has, the nearest one still to come."""
    today = today or date.today()
    found = []
    for d in docs:
        session = calendar_session(d) if d.get("category") == "calendar" else None
        events = read_events(d) if session else []
        if events:
            found.append({**session, "url": d["url"], "events": events})
    found.sort(key=lambda c: (c["end"], c["even"]), reverse=True)
    started = [c for c in found if min(e["start"] for e in c["events"]) <= today]
    return (started or found[::-1] or [None])[0]
    

CALENDAR = load_current_calendar()
if CALENDAR:
    events, CAL_URL = CALENDAR["events"], CALENDAR["url"]   # used by study plan / .ics
else:
    events, CAL_URL = [], None

# checked in this order, so specific phrases come first
KEYWORDS = [(re.compile(pattern), word) for pattern, word in (
    (r"class test", "class test"),
    (r"exam form", "exam form"),
    (r"theory exam", "theory exam"),
    (r"practical|viva", "practical"),
    (r"teaching end|class(es)? end|last class", "teaching end"),
    (r"class(es)?\b.*\b(begin|start|commence)|"
     r"\b(begin|start|commence)\w*\b.*\bclass", "commences"),
)]
NOT_CALENDAR = re.compile(r"holiday|puja|pooja")     # answered from documents instead
UPCOMING = re.compile(
    r"what('?s| is)? (coming( up)?( next)?|next|upcoming)\W*$|"
    r"upcoming (academic )?(dates|events|deadlines)")
FIRST_SEM = re.compile(r"\b(1st|first)[ -](sem|year)")

def other_session(q):
    """True if the question names a term or year other than the loaded calendar's."""
    term = re.search(r"\b(odd|even)\b", q)
    year = re.search(r"\b(20\d\d)\b", q)
    return bool((term and (term.group(1) == "even") != CALENDAR["even"]) or
                (year and int(year.group(1)) not in (CALENDAR["end"] - 1, CALENDAR["end"])))

def show(e):
    when = f"{e['start']:%d %B %Y}"
    if e["end"] != e["start"]:
        when += f" to {e['end']:%d %B %Y}"
    print(f"- {e['name']}: {when}")

def answer_calendar(q):
    """Answers a calendar question and returns True; returns False if it isn't one."""
    if not CALENDAR or NOT_CALENDAR.search(q) or other_session(q):
        return False                                 # older calendars: use the documents
    if UPCOMING.search(q):
        today = date.today()
        items = sorted((e for e in events if e["end"] >= today), key=lambda e: e["start"])
    else:
        word = next((w for p, w in KEYWORDS if p.search(q)), None)
        if word is None:
            return False
        items = [e for e in events if word in e["name"].lower()]

    if FIRST_SEM.search(q):
        print("For 1st semester, follow the university notification.")
    elif not items:
        print("No matching dates in this calendar.")
    else:
        print(f"{CALENDAR['label']}:")
        for e in items:
            show(e)
    print("Source:", CAL_URL)
    return True
