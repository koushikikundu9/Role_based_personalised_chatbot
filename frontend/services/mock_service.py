"""The ONLY file the UI talks to. Every function here becomes a FastAPI call later.
Authorisation checks (who owns what, which student sees which quiz) are written here as the backend must enforce them."""
import json
import re
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from config import (
    BACKEND_KEY,
    BACKEND_URL,
    COLLEGE_FULL_NAME,
    COLLEGE_INFO,
    DEPARTMENT_NAMES,
    DEPARTMENTS,
    SECTIONS,
)
from services import local_store as store

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PW = 6

# ---------- helpers ----------
def _initials(name):
    p = name.split()
    return (p[0][0] + (p[-1][0] if len(p) > 1 else "")).upper()

def _public(u):
    out = {k: v for k, v in u.items() if k != "password"}
    out["initials"] = _initials(u["name"])
    return out

def _class_of(d, cid):
    return next((c for c in d["classes"] if c["id"] == cid), None)

def _with_class(d, item):
    c = _class_of(d, item["class_id"]) or {}
    t = d["users"].get(item["teacher"], {}).get("name", "")
    return {**item, "dept": c.get("dept"), "sem": c.get("sem"), "section": c.get("section"),
            "subject": c.get("subject"), "teacher_name": t}

def _me(d, u):
    return d["users"].get(u["email"])

def _matches(me, v):
    return (v["dept"], v["sem"], v["section"]) == (me["dept"], me["sem"], me["section"])

def _check_new_account(name, email, password, users):
    if len(name.strip()) < 2:
        return "Enter your full name."
    if not EMAIL_RE.match(email.strip()):
        return "Enter a valid email address."
    if len(password) < MIN_PW:
        return f"Password must be at least {MIN_PW} characters."
    if email.strip().lower() in users:
        return "An account with this email already exists. Please log in."
    return None

def _multipart_request(url, fields, file_name, file_bytes):
    boundary = uuid.uuid4().hex
    chunks = []
    for name, value in fields.items():
        chunks += [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
            str(value).encode("utf-8"),
            b"\r\n",
        ]
    safe_name = file_name.replace('"', "")
    chunks += [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="file"; filename="{safe_name}"\r\n'.encode(),
        b"Content-Type: application/octet-stream\r\n\r\n",
        file_bytes,
        b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    return Request(
        url,
        data=b"".join(chunks),
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "x-backend-key": BACKEND_KEY,
        },
        method="POST",
    )

# ---------- auth ----------
def login(role, email, password):
    """TODO(FastAPI): POST /auth/login -> JWT + profile."""
    u = store.load()["users"].get(email.strip().lower())
    if not u or u["role"] != role or not store.check_password(password, u["password"]):
        return None
    return _public(u)

def get_user(email):
    """TODO(FastAPI): GET /me"""
    return _public(store.load()["users"][email])

def register_student(name, email, password, dept, year, sem, section):
    """TODO(FastAPI): POST /auth/register/student"""
    d = store.load()
    err = _check_new_account(name, email, password, d["users"])
    if not err and (dept not in DEPARTMENTS or section not in SECTIONS or year not in (1, 2, 3, 4) or sem not in (2 * year - 1, 2 * year)):
        err = "Select valid academic details."
    if err:
        return False, err
    e = email.strip().lower()
    d["users"][e] = {"name": name.strip(), "email": e, "role": "student", "password": store.hash_password(password),
                     "dept": dept, "year": year, "sem": sem, "section": section, "created": store.now()}
    store.save(d)
    return True, "Account created. Please log in."

def register_teacher(name, email, password):
    """TODO(FastAPI): POST /auth/register/teacher"""
    d = store.load()
    err = _check_new_account(name, email, password, d["users"])
    if err:
        return False, err
    e = email.strip().lower()
    d["users"][e] = {"name": name.strip(), "email": e, "role": "teacher", "password": store.hash_password(password),
                     "created": store.now()}
    store.save(d)
    return True, "Account created. Please log in."

def update_student_academics(email, year, sem, section):
    """TODO(FastAPI): PATCH /student/academics"""
    d = store.load()
    if year not in (1, 2, 3, 4) or sem not in (2 * year - 1, 2 * year) or section not in SECTIONS:
        return False, "Select valid academic details."
    d["users"][email].update(year=year, sem=sem, section=section)
    store.save(d)
    return True, "Academic details updated."

def change_password(email, current, new):
    """TODO(FastAPI): POST /auth/change-password"""
    d = store.load()
    u = d["users"][email]
    if not store.check_password(current, u["password"]):
        return False, "Current password is incorrect."
    if len(new) < MIN_PW:
        return False, f"New password must be at least {MIN_PW} characters."
    u["password"] = store.hash_password(new)
    store.save(d)
    return True, "Password changed."

# ---------- public chatbot ----------
I = COLLEGE_INFO
PUBLIC_FAQ = {
    ("course", "programme", "btech"): "The college offers B.Tech programmes in: " + "; ".join(f"{v} ({k})" for k, v in DEPARTMENT_NAMES.items()) + ".",
    ("department",): "The college has five B.Tech departments: " + ", ".join(DEPARTMENTS) + ".",
    ("admission", "apply", "eligib"): f"For admission details, please visit {I['website']} or call {I['phone']}.",
    ("facilit", "library", "hostel", "lab"): f"For details about campus facilities, please visit {I['website']} or call {I['phone']}.",
    ("contact", "phone", "email", "address", "where"): f"Address: {I['address']}. Phone: {I['phone']}. Website: {I['website']}. The office closes at {I['closes']}.",
    ("about", "overview", "tell me"): f"{COLLEGE_FULL_NAME} is a college in Kolkata, founded in {I['founded']}. Enrollment is {I['enrollment']}. It is rated {I['rating']}.",
}

def general_answer(q):
    """TODO(FastAPI): POST /chat/public. The backend must search ONLY the public collection."""
    time.sleep(0.3)
    ql = q.lower()
    for keys, ans in PUBLIC_FAQ.items():
        if any(k in ql for k in keys):
            return ans
    return "I can answer questions about courses, departments, admissions, facilities and contact details. Try one of the topics on the right."

def role_answer(role, q, ctx):
    """TODO(FastAPI): POST /chat/{role}. The backend filters documents by department, semester, section and subject."""
    profile = ctx if role == "student" and isinstance(ctx, dict) else None
    if not BACKEND_KEY:
        return "Backend key is not configured. Set BACKEND_KEY before starting Streamlit."

    payload = {"question": q, "role": role}
    if profile:
        payload["profile"] = profile
    request = Request(
        f"{BACKEND_URL.rstrip('/')}/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-backend-key": BACKEND_KEY,
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=300) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8")).get("detail", str(error))
        except (json.JSONDecodeError, UnicodeDecodeError):
            detail = str(error)
        return f"Backend error ({error.code}): {detail}"
    except (URLError, TimeoutError) as error:
        return f"Cannot reach the backend at {BACKEND_URL}: {error}"

    answer = data.get("response")
    if not isinstance(answer, str):
        return "Backend returned an invalid chat response."
    return answer

# ---------- curriculum catalogue (suggestions for subjects) ----------
COMMON = {1: ["Engineering Mathematics I", "Engineering Physics", "Basic Electrical Engineering", "Programming for Problem Solving"],
          2: ["Engineering Mathematics II", "Engineering Chemistry", "Engineering Graphics", "Communication Skills"]}
SUBJECTS = {
    "CSE": {3: ["Data Structures", "Discrete Mathematics", "Digital Logic", "Object Oriented Programming"],
            4: ["Design and Analysis of Algorithms", "Database Management Systems", "Computer Organization", "Operating Systems"],
            5: ["Machine Learning", "Compiler Design", "Computer Networks", "Software Engineering"],
            6: ["Artificial Intelligence", "Web Technologies", "Information Security", "Cloud Computing"],
            7: ["Distributed Systems", "Data Mining", "Elective I", "Project Phase I"]},
    "ECE": {3: ["Signals and Systems", "Analog Electronics", "Network Theory", "Digital Electronics"],
            4: ["Electromagnetic Theory", "Analog Communication", "Microprocessors", "Control Systems"],
            5: ["Digital Signal Processing", "VLSI Design", "Digital Communication", "Antenna Theory"],
            6: ["Embedded Systems", "Wireless Communication", "Information Theory", "Optical Communication"],
            7: ["Microwave Engineering", "IoT Systems", "Elective I", "Project Phase I"]},
    "EE":  {3: ["Circuit Theory", "Electrical Machines I", "Analog Electronics", "Electromagnetic Fields"],
            4: ["Electrical Machines II", "Power Systems I", "Control Systems", "Measurements and Instrumentation"],
            5: ["Power Electronics", "Power Systems II", "Microprocessors", "Signals and Systems"],
            6: ["Electric Drives", "Protection and Switchgear", "Digital Signal Processing", "Renewable Energy"],
            7: ["High Voltage Engineering", "Power System Operation", "Elective I", "Project Phase I"]},
    "AIML": {3: ["Data Structures", "Probability and Statistics", "Python for Machine Learning", "Discrete Mathematics"],
             4: ["Design and Analysis of Algorithms", "Database Management Systems", "Linear Algebra for ML", "Operating Systems"],
             5: ["Machine Learning", "Deep Learning", "Natural Language Processing", "Computer Vision"],
             6: ["Reinforcement Learning", "Big Data Analytics", "Generative AI", "MLOps"],
             7: ["Advanced Deep Learning", "AI Ethics", "Elective I", "Project Phase I"]},
    "IT":  {3: ["Data Structures", "Digital Logic", "Object Oriented Programming", "Discrete Mathematics"],
            4: ["Database Management Systems", "Operating Systems", "Computer Networks", "Software Engineering"],
            5: ["Web Technologies", "Information Security", "Data Mining", "Cloud Computing"],
            6: ["Mobile Application Development", "Big Data Analytics", "DevOps", "Human Computer Interaction"],
            7: ["Enterprise Systems", "Internet of Things", "Elective I", "Project Phase I"]},
}
def subjects_for(dept, sem):
    """TODO(FastAPI): GET /catalogue/subjects?dept=&sem="""
    if sem in COMMON:
        return COMMON[sem]
    if sem == 8:
        return ["Elective II", "Elective III", "Project Phase II", "Seminar"]
    return SUBJECTS[dept][sem]

# ---------- teacher: classes ----------
def list_classes(teacher_email):
    """TODO(FastAPI): GET /teacher/classes"""
    return [c for c in store.load()["classes"] if c["teacher"] == teacher_email]

def _class_error(d, teacher, dept, sem, section, subject, skip_id=None):
    if dept not in DEPARTMENTS or section not in SECTIONS or sem not in range(1, 9):
        return "Select a valid department, semester and section."
    if len(subject.strip()) < 2:
        return "Enter a subject name."
    for c in d["classes"]:
        if c["id"] != skip_id and c["teacher"] == teacher and (c["dept"], c["sem"], c["section"], c["subject"].lower()) == (dept, sem, section, subject.strip().lower()):
            return "You already teach this subject in that section."
    return None

def add_class(teacher_email, dept, sem, section, subject):
    """TODO(FastAPI): POST /teacher/classes"""
    d = store.load()
    err = _class_error(d, teacher_email, dept, sem, section, subject)
    if err:
        return False, err
    d["classes"].append({"id": store.new_id(), "teacher": teacher_email, "dept": dept, "sem": sem,
                         "section": section, "subject": subject.strip()})
    store.save(d)
    return True, "Class added."

def update_class(class_id, teacher_email, dept, sem, section, subject):
    """TODO(FastAPI): PUT /teacher/classes/{id} (backend checks ownership)"""
    d = store.load()
    c = _class_of(d, class_id)
    if not c or c["teacher"] != teacher_email:
        return False, "Class not found."
    err = _class_error(d, teacher_email, dept, sem, section, subject, skip_id=class_id)
    if err:
        return False, err
    c.update(dept=dept, sem=sem, section=section, subject=subject.strip())
    store.save(d)
    return True, "Class updated."

def delete_class(class_id, teacher_email):
    """TODO(FastAPI): DELETE /teacher/classes/{id}. Also removes its documents, quizzes and attempts."""
    d = store.load()
    c = _class_of(d, class_id)
    if not c or c["teacher"] != teacher_email:
        return False, "Class not found."
    qids = {q["id"] for q in d["quizzes"] if q["class_id"] == class_id}
    d["classes"] = [x for x in d["classes"] if x["id"] != class_id]
    d["documents"] = [x for x in d["documents"] if x["class_id"] != class_id]
    d["quizzes"] = [x for x in d["quizzes"] if x["class_id"] != class_id]
    d["attempts"] = [a for a in d["attempts"] if a["quiz_id"] not in qids]
    store.save(d)
    return True, "Class deleted."

# ---------- teacher: documents ----------
def add_document(teacher_email, class_id, name, size_kb, file_bytes):
    """Upload a file to the backend, then record it in the local demo store."""
    d = store.load()
    c = _class_of(d, class_id)
    if not c or c["teacher"] != teacher_email:
        return False, "Class not found."
    if not BACKEND_KEY:
        return False, "Backend key is not configured."
    request = _multipart_request(
        f"{BACKEND_URL.rstrip('/')}/documents/upload",
        {
            "title": name,
            "department": c["dept"],
            "semester": c["sem"],
            "subject": c["subject"],
            "access": "all",
            "uploaded_by": teacher_email,
        },
        name,
        file_bytes,
    )
    try:
        with urlopen(request, timeout=300) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            detail = json.loads(error.read().decode("utf-8")).get("detail", str(error))
        except (json.JSONDecodeError, UnicodeDecodeError):
            detail = str(error)
        return False, f"Backend error ({error.code}): {detail}"
    except (URLError, TimeoutError) as error:
        return False, f"Cannot reach the backend at {BACKEND_URL}: {error}"
    if data.get("status") != "ok":
        return False, "Backend returned an invalid upload response."
    d["documents"].insert(0, {"id": store.new_id(), "class_id": class_id, "teacher": teacher_email, "name": name,
                              "size_kb": size_kb, "status": "Ready", "uploaded": store.now()})
    store.save(d)
    return True, "Document uploaded."

def list_documents(teacher_email):
    """TODO(FastAPI): GET /documents"""
    d = store.load()
    return [_with_class(d, x) for x in d["documents"] if x["teacher"] == teacher_email]

def delete_document(doc_id, teacher_email):
    """TODO(FastAPI): DELETE /documents/{id}"""
    d = store.load()
    d["documents"] = [x for x in d["documents"] if not (x["id"] == doc_id and x["teacher"] == teacher_email)]
    store.save(d)

# ---------- teacher: quizzes ----------
def create_quiz(teacher_email, class_id, title, questions):
    """TODO(FastAPI): POST /quizzes"""
    d = store.load()
    c = _class_of(d, class_id)
    if not c or c["teacher"] != teacher_email:
        return False, "Class not found."
    d["quizzes"].append({"id": store.new_id(), "class_id": class_id, "teacher": teacher_email, "title": title.strip(),
                         "created": store.now(), "questions": questions})
    store.save(d)
    return True, "Quiz published."

def list_quizzes(teacher_email):
    """TODO(FastAPI): GET /teacher/quizzes"""
    d = store.load()
    out = []
    for q in d["quizzes"]:
        if q["teacher"] == teacher_email:
            v = _with_class(d, q)
            v["attempts"] = sum(1 for a in d["attempts"] if a["quiz_id"] == q["id"])
            out.append(v)
    return out

def delete_quiz(quiz_id, teacher_email):
    """TODO(FastAPI): DELETE /quizzes/{id}"""
    d = store.load()
    d["quizzes"] = [x for x in d["quizzes"] if not (x["id"] == quiz_id and x["teacher"] == teacher_email)]
    d["attempts"] = [a for a in d["attempts"] if a["quiz_id"] != quiz_id or any(q["id"] == quiz_id for q in d["quizzes"])]
    store.save(d)

# ---------- student: materials and quizzes ----------
def materials_for_student(u):
    """TODO(FastAPI): GET /student/materials (backend matches department, semester and section from the token)."""
    d = store.load()
    me = _me(d, u)
    return [v for v in (_with_class(d, x) for x in d["documents"]) if _matches(me, v)]

def _latest_attempts(d, email):
    latest = {}
    for a in d["attempts"]:
        if a["student"] == email:
            latest[a["quiz_id"]] = a
    return latest

def quizzes_for_student(u):
    """TODO(FastAPI): GET /student/quizzes"""
    d = store.load()
    me = _me(d, u)
    latest = _latest_attempts(d, u["email"])
    out = []
    for q in d["quizzes"]:
        v = _with_class(d, q)
        if _matches(me, v):
            a = latest.get(q["id"])
            out.append({"id": q["id"], "title": q["title"], "subject": v["subject"], "teacher_name": v["teacher_name"],
                        "n": len(q["questions"]), "score": a["score"] if a else None, "total": a["total"] if a else None})
    return out

def get_quiz_for_student(u, quiz_id):
    """TODO(FastAPI): GET /quizzes/{id}. Correct answers are never sent to the browser."""
    d = store.load()
    me = _me(d, u)
    q = next((x for x in d["quizzes"] if x["id"] == quiz_id), None)
    if not q or not _matches(me, _with_class(d, q)):
        return None
    return {"id": q["id"], "title": q["title"], "questions": [{"q": x["q"], "opts": x["opts"]} for x in q["questions"]]}

def submit_attempt(u, quiz_id, answers):
    """TODO(FastAPI): POST /quizzes/{id}/attempts. The backend scores the answers."""
    d = store.load()
    me = _me(d, u)
    q = next((x for x in d["quizzes"] if x["id"] == quiz_id), None)
    if not q or not _matches(me, _with_class(d, q)):
        return None
    score = sum(1 for a, x in zip(answers, q["questions"]) if a == x["ans"])
    d["attempts"].append({"id": store.new_id(), "quiz_id": quiz_id, "student": u["email"], "score": score,
                          "total": len(q["questions"]), "at": store.now()})
    store.save(d)
    return score, len(q["questions"])

def quiz_progress(u):
    """TODO(FastAPI): GET /student/quiz-progress"""
    items = quizzes_for_student(u)
    taken = [i for i in items if i["score"] is not None]
    avg = round(sum(i["score"] / i["total"] * 100 for i in taken) / len(taken)) if taken else None
    return {"available": len(items), "taken": len(taken), "remaining": len(items) - len(taken), "avg": avg}

# ---------- admin ----------
def admin_overview():
    """TODO(FastAPI): GET /admin/overview"""
    d = store.load()
    roles = [u["role"] for u in d["users"].values()]
    return {"students": roles.count("student"), "teachers": roles.count("teacher"), "classes": len(d["classes"]),
            "documents": len(d["documents"]), "quizzes": len(d["quizzes"]), "attempts": len(d["attempts"])}

def list_users(role):
    """TODO(FastAPI): GET /admin/users?role="""
    d = store.load()
    out = []
    for u in d["users"].values():
        if u["role"] == role:
            v = _public(u)
            if role == "teacher":
                v["classes"] = sum(1 for c in d["classes"] if c["teacher"] == u["email"])
            out.append(v)
    return out

def reset_password(email, new_password):
    """TODO(FastAPI): POST /admin/users/{email}/reset-password"""
    d = store.load()
    u = d["users"].get(email)
    if not u or u["role"] == "admin":
        return False, "Account not found."
    if len(new_password) < MIN_PW:
        return False, f"Temporary password must be at least {MIN_PW} characters."
    u["password"] = store.hash_password(new_password)
    store.save(d)
    return True, f"Password reset for {email}."

def delete_user(email):
    """TODO(FastAPI): DELETE /admin/users/{email}"""
    d = store.load()
    u = d["users"].get(email)
    if not u or u["role"] == "admin":
        return False, "Account not found."
    del d["users"][email]
    if u["role"] == "teacher":
        cids = {c["id"] for c in d["classes"] if c["teacher"] == email}
        qids = {q["id"] for q in d["quizzes"] if q["teacher"] == email}
        d["classes"] = [c for c in d["classes"] if c["id"] not in cids]
        d["documents"] = [x for x in d["documents"] if x["teacher"] != email]
        d["quizzes"] = [q for q in d["quizzes"] if q["teacher"] != email]
        d["attempts"] = [a for a in d["attempts"] if a["quiz_id"] not in qids]
    else:
        d["attempts"] = [a for a in d["attempts"] if a["student"] != email]
    store.save(d)
    return True, f"Deleted {email}."

def admin_tables():
    """TODO(FastAPI): GET /admin/content"""
    d = store.load()
    names = {e: u["name"] for e, u in d["users"].items()}
    qt = {q["id"]: q["title"] for q in d["quizzes"]}
    return {
        "classes": [{"Teacher": names.get(c["teacher"], ""), "Department": c["dept"], "Semester": c["sem"],
                     "Section": c["section"], "Subject": c["subject"]} for c in d["classes"]],
        "documents": [{"Name": x["name"], "Teacher": x["teacher_name"], "Department": x["dept"], "Semester": x["sem"],
                       "Section": x["section"], "Subject": x["subject"], "Status": x["status"], "Uploaded": x["uploaded"]}
                      for x in (_with_class(d, y) for y in d["documents"])],
        "quizzes": [{"Title": x["title"], "Teacher": x["teacher_name"], "Department": x["dept"], "Semester": x["sem"],
                     "Section": x["section"], "Subject": x["subject"], "Questions": len(x["questions"])}
                    for x in (_with_class(d, y) for y in d["quizzes"])],
        "attempts": [{"Student": names.get(a["student"], a["student"]), "Quiz": qt.get(a["quiz_id"], ""),
                      "Score": f"{a['score']}/{a['total']}", "When": a["at"]} for a in d["attempts"]],
    }
