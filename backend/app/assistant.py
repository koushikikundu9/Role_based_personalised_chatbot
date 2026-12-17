import contextlib
import difflib
import io
import re
import threading

from app.agents.academic import academic_agent, route
from app.agents.policy import policy_agent
from app.agents.practice import PRACTICE, practice
from app.agents.schedule import answer_calendar, show_routine

_assistant_lock = threading.RLock()

# ---- the assistant: decides where each question goes ----
ROUTINE = re.compile(r"routine|time.?table")
TERMS = ["routine", "timetable", "semester", "holiday", "classes", "class",
         "calendar", "exam", "teaching", "upcoming", "coming", "practical",
         "theory", "begin", "start"]

def fix_spelling(question):
    def fix(m):
        word = m.group()
        if word.lower() in TERMS:
            return word
        close = difflib.get_close_matches(word.lower(), TERMS, n=1, cutoff=0.82)
        return close[0] if close else word
    return re.sub(r"[A-Za-z]{4,}", fix, question)

def assistant(question, role="student", profile=None):
    question = question.strip()
    if not question:
        raise ValueError("question must not be empty")
    fixed = fix_spelling(question)        # used for routing only
    q = fixed.lower()

    with _assistant_lock:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            if role not in {"student", "teacher"}:
                raise ValueError("role must be 'student' or 'teacher'")
            if ROUTINE.search(q):
                show_routine(fixed, role, profile)
            elif role == "student" and profile and PRACTICE.search(question):
                practice(question, profile)
            elif answer_calendar(q):
                pass
            elif role == "student" and route(question, profile) == "academic":
                academic_agent(question, profile)
            else:
                policy_agent(question, role, profile)
        return output.getvalue().strip()
