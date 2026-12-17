import re
import time

from app import retrieval
from app.agents import schedule
from app.agents.academic import OUT_OF_SCOPE
from app.assistant import assistant
from app.retrieval import build_sparse, get_collection, get_model, rank, retrieve

CALENDAR = schedule.CALENDAR

me   = {"department": "CSE", "semester": 4, "admission_year": 2024}     # 4th sem, even 2025-26
sem5 = {"department": "CSE", "semester": 5, "admission_year": 2024}     # 5th sem, odd 2026-27
DOC_TESTS = [
 ("policy",     "What is the role of a mentor in the mentoring policy?", r"mentoring-policy"),
 ("policy",     "What are the objectives of the research and development policy?", r"research-development-policy"),
 ("policy",     "How is consultancy revenue shared?", r"consultancy-policy"),
 ("service",    "What leave are staff members entitled to?", r"service-regulation"),
 ("service",    "What are the conduct rules for employees?", r"service-regulation"),
 ("ragging",    "What actions are taken against ragging?", r"anti-ragging"),
 ("admission",  "What is the eligibility for B.Tech admission in 2026?", r"admission-web-general-information-2026-ug"),
 ("admission",  "What is the eligibility for M.Tech admission?", r"information-2026-pg"),
 ("admission",  "What is the AICTE Swanath scholarship or another scholarship offered?", r"swanath|information-2026|brochure|annual"),
 ("notice",     "How do I collect my registration certificate?", r"registration-ertificate"),
 ("notice",     "What is the notice about stream change?", r"stream-change"),
 ("notice",     "Why were classes suspended in August 2026?", r"class-suspended"),
 ("notice",     "What is the notice about the first semester lab manual?", r"lab-manual"),
 ("notice",     "What are the fees mentioned for 3rd semester students?", r"fees-3sem"),
 ("notice",     "What is the notice for WBJEE counselling?", r"wbjee"),
 ("notice",     "What is the schedule for JELET admission counselling?", r"jelet|lateral"),
 ("approval",   "Which programmes have NBA accreditation?", r"nba"),
 ("approval",   "What is the approved intake for 2025-26?", r"eoa-2025-26|affiliation|mandatory"),
 ("approval",   "Is the college affiliated to MAKAUT for 2025-26?", r"affiliation|eoa"),
 ("report",     "What activities are described in the 2024-25 annual report?", r"2024-2025_-annual-report|annual-report_24-25"),
 ("report",     "What does the 2023-24 accounts statement show as total income?", r"accounts-2023-24"),
 ("report",     "How many students were placed according to NIRF data?", r"st\.-thomas-college|annual"),
 ("general",    "What facilities does the college brochure mention?", r"brochure"),
 ("general",    "What are the library facilities?", r"disclosure|brochure|annual"),
 ("activity",   "What activities are planned in the IIC 8.0 calendar?", r"iic-8\.0"),
 ("study",      "Where can I find CSE question banks?", r"question-bank"),
 ("study",      "Are there video lectures for students?", r"video"),
 ("newsletter", "What is published in the Bits and Bytes newsletter?", r"cse_vol"),
]
clean = [(question, source) for _, question, source in DOC_TESTS]

MESSY = [
    ("wat does a mentor do", r"mentoring-policy"),
    ("consultancy money how is it split", r"consultancy-policy"),
    ("leaves for staff??", r"service-regulation"),
    ("ragging punishment", r"anti-ragging"),
    ("mtech admsn eligiblity", r"information-2026-pg"),
    ("how 2 get reg certificate", r"registration-ertificate"),
    ("can i change my stream", r"stream-change"),
    ("libary facilty", r"disclosure|brochure|annual"),
    ("cse qn bank", r"question-bank"),
    ("jelet counseling date", r"jelet|lateral"),
]

# same documents as the clean questions, asked in different words
PARAPHRASED = [
 ("What is the punishment for ragging?",                      r"anti-ragging"),
 ("Who can be a mentor and what do they do?",                 r"mentoring-policy"),
 ("How are consultancy earnings split between faculty and the college?", r"consultancy-policy"),
 ("What are the leave rules for teachers?",                   r"service-regulation"),
 ("rules of conduct for staff",                               r"service-regulation"),
 ("Am I eligible for M.Tech admission?",                      r"information-2026-pg"),
 ("who can take admission in B.Tech 2026",                    r"admission-web-general-information-2026-ug"),
 ("WBJEE counselling notice",                                 r"wbjee"),
 ("why was college closed in august 2026",                    r"class-suspended"),
 ("which courses are NBA accredited",                         r"nba"),
 ("annual report 2024-25 summary",                            r"annual-report"),
]

def find(ranked, source):
    for i, r in enumerate(ranked, 1):
        if re.search(source, r[2]["url"].lower()):
            return i, r[0]
    return None, 0.0

def evaluate(name, tests, fetch=lambda q: retrieve(q, "student", me)):
    hits = {1: 0, 3: 0, 5: 0, 8: 0}
    rr = seconds = 0.0
    misses = []
    for question, source in tests:
        start = time.time()
        ranked = fetch(question)
        seconds += time.time() - start
        pos, _ = find(ranked, source)
        if pos:
            rr += 1 / pos
            for k in hits:
                hits[k] += pos <= k
        if not pos or pos > 8:
            misses.append((question, pos))
    n = len(tests)
    print(f"{name} ({n}): " + " | ".join(f"Hit@{k} {hits[k]/n:.1%}" for k in hits)
          + f" | MRR {rr/n:.3f} | {seconds/n:.1f}s per question")
    for question, pos in misses:
        print(f"   missed: rank {pos} | {question}")


def run(question, role="student", profile=None):
    return assistant(question, role, profile)

TESTS = [
 ("smalltalk", "hi",                       "student", None, ["I can:"], ["Sources"]),
 ("smalltalk", "thanks",                   "student", None, ["I can:"], ["Sources"]),
 ("smalltalk", "what can you do",          "student", None, ["I can:"], ["Sources"]),
 ("smalltalk", "who are you",              "student", None, ["I can:"], ["Sources"]),
 ("smalltalk", "help",                     "student", None, ["I can:"], ["Sources"]),

 ("routine", "4th semester routine for CSE",   "student", None, ["2nd-Year-25-26-even", "CSE"], []),
 ("routine", "routine for sem 4 cse",          "student", None, ["2nd-Year-25-26-even"], []),
 ("routine", "fourth sem time table ece",      "student", None, ["2nd-Year-25-26-even", "ECE"], []),
 ("routine", "4th sem routin for cse",         "student", None, ["2nd-Year-25-26-even"], []),
 ("routine", "2nd year routine",               "student", None, ["2nd-Year-25-26-even"], []),
 ("routine", "2nd semester routine",           "student", None, ["1st-Year-25-26-even"], []),
 ("routine", "6th sem routine cse",            "student", None, ["3rd-Year-25-26-even"], []),
 ("routine", "8th sem routine",                "student", None, ["4th-Year-25-26-even"], []),
 ("routine", "mtech 2nd sem routine",          "student", None, ["MTECH-2nd-sem"], ["Year-25-26"]),
 ("routine", "3rd sem routine",                "student", None, ["don't have"], ["http"]),
 ("routine", "my routine",                     "student", me,   ["2nd-Year-25-26-even", "CSE"], []),
 ("routine", "my routine",                     "student", sem5, ["don't have a routine for semester 5"], []),
 ("routine", "my routine",                     "student", None, ["Which semester"], ["http"]),
 ("routine", "routine",                        "student", None, ["Which semester"], ["http"]),

 ("calendar", "when do classes begin",         "student", None, ["Source:"], ["couldn't find"]),
 ("calendar", "theory exam dates",             "student", None, ["Theory Exam", "Source:"], []),
 ("calendar", "class test dates",              "student", None, ["Class Test", "Source:"], []),
 ("calendar", "when is the exam form date",    "student", None, ["Exam form", "Source:"], []),
 ("calendar", "when are the practicals",       "student", None, ["Practical", "Source:"], []),
 ("calendar", "upcoming events",               "student", None, ["Source:"], []),
 ("calendar", "what is coming up next",        "student", None, ["Source:"], []),
 ("calendar", "when do 1st sem classes begin", "student", None, ["1st semester"], []),
 ("calendar", "wen do clases begin",           "student", None, ["Source:"], []),
 ("calendar-other", "theory exam 2025",        "student", None, [], [f"{CALENDAR['label']}:"] if CALENDAR else []),
 ("calendar-other", "theory exam in even sem" if not CALENDAR or not CALENDAR["even"] else "theory exam in odd sem",
                                              "student", None, [], [f"{CALENDAR['label']}:"] if CALENDAR else []),
 ("calendar-other", "holiday list",            "student", None, [], [f"{CALENDAR['label']}:"] if CALENDAR else []),
]

# ---------- extra tests: policy answers + study help + practice ----------
count = lambda pat, o: len(re.findall(pat, o))
Qs     = lambda o: count(r"(?m)^Q\d+\.", o)
quiz_n = lambda o: count(r"(?m)^\s*\d+\.\s+\S", re.split(r"(?i)answer key", o)[0])
seq    = lambda s: set(re.findall(r"(?:\d+\s*,\s*){4,}\d+", s.replace(" ", "")))
def make_ok(n):
    def check(output):
        past = " ".join(
            text
            for text, meta in retrieval.all_chunks()
            if meta["category"] == "paper"
        )
        return (
            Qs(output) == n
            and "marks" in output
            and not re.search(r"\b20\d\d\b", output)
            and not (seq(output) & seq(past))
        )

    return check
paper_ok = lambda o: all(f"Group {g}" in o for g in "ABC") and Qs(o) >= 15
past_n   = lambda n: (lambda o: count("question paper", o) == n)
def quiz_ok(n):                 # format only: n questions, 4 options each, one key letter per question
    def f(o):
        parts = re.split(r"(?i)answer key", o)
        return (len(parts) > 1 and quiz_n(o) == n and count(r"(?m)^\W*[A-D][\).]", parts[0]) >= 4 * n
                and count(r"\b\d+[\.\)]\s*\**([A-D])\b", parts[1]) == n)
    return f

S = "student"
POLICY_TESTS = [("policy", q, S, me, must, no) for q, must, no in [
 ("What actions are taken against ragging?",              ["suspension", "rustication", "expulsion"], ["couldn't find"]),
 ("What is the role of a mentor in the mentoring policy?", ["mentor"], ["couldn't find"]),
 ("What leave are staff members entitled to?",            [], ["couldn't find"]),
 ("How is consultancy revenue shared?",                   [], ["couldn't find"]),
 ("What is the eligibility for B.Tech admission in 2026?", [], ["couldn't find"]),
 ("What is the eligibility for M.Tech admission?",        [], ["couldn't find"]),
 ("Which programmes have NBA accreditation?",             [], ["couldn't find"]),
 ("Why were classes suspended in August 2026?",           [], ["couldn't find"]),
 ("What is line of balance?",                             ["plan"], ["couldn't find"]),
 ("who won the cricket world cup",                        ["couldn't find"], []),
 ("what is the capital of France",                        ["couldn't find"], []),
 ("write me a poem about monsoon",                        ["couldn't find"], []),
 ("what is the fee for the MBA programme",               ["couldn't find"], [])]]

ACADEMIC_TESTS = [
 ("study", "explain deadlock",                           S, sem5, ["mutual exclusion", "circular wait"], []),
 ("study", "explain semaphores",                         S, sem5, ["semaphore", "shared"], []),
 ("study", "difference between process and thread",      S, sem5, ["thread", "process"], []),
 ("study", "explain paging",                             S, sem5, ["page", "physical"], []),
 ("study", "what is a critical section",                S, sem5, ["critical section"], []),
 ("study", "explain the banker's algorithm",             S, sem5, ["banker"], []),
 ("study", "summarise disk scheduling",                  S, sem5, ["sstf", "scan"], []),
 ("study", "what is in unit 4 of the operating systems syllabus", S, sem5, ["deadlock"], []),
 ("scope", "explain photosynthesis",                     S, sem5, [OUT_OF_SCOPE], []),
 ("scope", "practice questions on photosynthesis",       S, sem5, [OUT_OF_SCOPE], []),
 ("scope", "make 3 questions on cricket rules",          S, sem5, [OUT_OF_SCOPE], []),
 ("scope", "give me a quiz on world war 2",              S, sem5, [OUT_OF_SCOPE], []),
 ("past",  "important questions on disk scheduling",     S, sem5, ["question paper", "marks"], []),
 ("past",  "give me hard questions from previous papers", S, sem5, [lambda o: count("question paper", o) >= 5], []),
 ("past",  "give me 2 hard questions from previous papers", S, sem5, [past_n(2)], []),
 ("past",  "previous year questions on deadlock",        S, sem5, ["question paper"], []),
 ("make",  "make questions on semaphores",               S, sem5, [make_ok(3)], []),
 ("make",  "give me 2 questions on deadlock",            S, sem5, [make_ok(2)], []),
 ("make",  "make 7 questions on process scheduling",     S, sem5, [make_ok(7)], []),
 ("make",  "practice questions on page replacement",     S, sem5, [make_ok(3)], []),
 ("make",  "practise questions on paging",               S, sem5, [make_ok(3)], []),
 ("make",  "pls give me som qs on deadlock",             S, sem5, [make_ok(3)], []),
 ("quiz",  "give me a quiz on deadlock",                 S, sem5, ["Quizzes have their own section"], []),
 ("quiz",  "give me a quiz on semaphores",               S, sem5, ["Quizzes have their own section"], []),
 ("quiz",  "five mcqs on paging",                        S, sem5, ["Quizzes have their own section"], []),
 ("quiz",  "3 mcq on disk scheduling",                   S, sem5, ["Quizzes have their own section"], []),
 ("quiz",  "mcq on deadlock plz",                        S, sem5, ["Quizzes have their own section"], []),
 ("paper", "make me a practice paper based on previous years", S, sem5, [paper_ok], []),
 ("paper", "make the whole question paper for operating systems", S, sem5, [paper_ok], []),
 ("paper", "give me a full mock paper",                 S, sem5, [paper_ok], [])]

SECTION = {"smalltalk": "Small talk", "routine": "Routine lookup", "calendar": "Academic calendar",
           "calendar-other": "Calendar (other sessions)", "policy": "Policy agent (college documents)",
           "study": "Academic agent: study help", "scope": "Out-of-field refusals", "past": "Past-paper questions",
           "make": "Generated questions", "quiz": "Quizzes", "paper": "Whole practice paper"}

# ---------- runner ----------
def run_tests(tests, only=None):
    rows = []
    selected = [
        test for test in tests if not only or test[0] in only
    ]
    for index, (group, question, role, profile, must, must_not) in enumerate(
        selected, 1
    ):
        print(
            f"[{index}/{len(selected)}] Running ({group}) {question}",
            flush=True,
        )
        start = time.time()
        try: out = run(question, role, profile)
        except Exception as error: out = f"ERROR {error!r}"
        low = out.lower()
        ok = (not out.startswith("ERROR") and all((m(out) if callable(m) else m.lower() in low) for m in must)
              and not any(m.lower() in low for m in must_not))
        rows.append({"group": group, "q": question, "ok": bool(ok), "secs": round(time.time() - start, 1), "out": out})
        print(
            f"[{'PASS' if ok else 'FAIL'}] {rows[-1]['secs']:5.1f}s "
            f"({group}) {question}",
            flush=True,
        )
    return rows

# ---------- access control (your tests, returned as a list) ----------
def access_results():
    R = []
    def report(label, ok):
        R.append((label, bool(ok)))
        print(
            f"  Access check [{len(R)}]: {'PASS' if ok else 'FAIL'} - {label}",
            flush=True,
        )

    TEXT = "Zebra protocol: internal moderation marks must be submitted by teachers in room 999."
    META = {"title": "Dummy teacher doc", "url": "test://dummy", "page": 1, "category": "policy",
            "access": "teacher", "department": "all", "semester": "all"}
    Q = "What is the Zebra protocol?"
    print("  Adding temporary access-control test document...", flush=True)
    sees = lambda role, profile=None: any(c["url"] == "test://dummy" for _, _, c in rank(Q, None, role, profile=profile))
    collection = get_collection()
    collection.add(ids=["dummy"], documents=[TEXT], metadatas=[META], embeddings=get_model().encode([TEXT], normalize_embeddings=True).tolist())
    try:
        build_sparse()
        report("student blocked from teacher-only doc", not sees("student", me))
        report("teacher allowed", sees("teacher"))
        collection.update(ids=["dummy"], metadatas=[{**META, "access": "all"}]); build_sparse()
        report("student sees it once public", sees("student", me))
        collection.update(ids=["dummy"], metadatas=[META])
        report("revoked doc blocked without index rebuild", not sees("student", me))
        collection.update(ids=["dummy"], metadatas=[{**META, "access": "all", "department": "ECE", "semester": "2"}]); build_sparse()
        report("ECE sem 2 student sees ECE doc", sees("student", {"department": "ECE", "semester": 2}))
        report("CSE sem 4 student does not", not sees("student", me))
        report("no-profile student does not", not sees("student"))
    finally:
        collection.delete(ids=["dummy"])
        build_sparse()
    notes = lambda role, profile=None: any("Inventory Management" in c["url"] for _, _, c in rank("What is line of balance?", None, role, profile=profile)[:5])
    report("CSE sem 4 student sees the notes", notes("student", me))
    report("ECE sem 2 student does not", not notes("student", {"department": "ECE", "semester": 2}))
    report("no-profile student does not", not notes("student"))
    report("teacher sees them", notes("teacher"))
    report("dummy cleaned up", "dummy" not in collection.get(ids=["dummy"])["ids"])
    return R

# ---------- retrieval (your lists, from the retrieval cell) ----------
def retrieval_scores():
    out = {}
    for label, tests in (("Clean", clean), ("Messy", MESSY), ("Paraphrased", PARAPHRASED)):
        print(
            f"  Retrieval set '{label}': {len(tests)} queries",
            flush=True,
        )
        ranks = []
        for index, (question, source) in enumerate(tests, 1):
            print(
                f"    [{index}/{len(tests)}] {question}",
                flush=True,
            )
            ranks.append(
                find(retrieve(question, "student", me), source)[0]
            )
        out[label] = {"hit5": sum(bool(r and r <= 5) for r in ranks) / len(ranks), "mrr": sum(1 / r for r in ranks if r) / len(ranks)}
        print(
            f"  '{label}' complete: Hit@5 {out[label]['hit5']:.1%}, "
            f"MRR {out[label]['mrr']:.3f}.",
            flush=True,
        )
    return out
