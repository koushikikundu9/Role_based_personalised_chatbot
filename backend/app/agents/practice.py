import difflib
import json
import re
from collections import defaultdict

from app.agents.academic import OUT_OF_SCOPE, belongs_to_dept
from app.config import PAPER_FILE, NOTES_MIN, SYLLABUS_MIN
from app.llm import generate
from app import retrieval

PRACTICE = re.compile(r"(?i)quiz|mcq|practi[cs]e|mock|test me|sample questions|model questions|previous[- ]year|past (year )?(papers?|questions?)|old papers|important questions|(hard|tough|difficult)\w* questions"
                      r"|(give|make|create|generate|write|set|prepare|need|want)\b.{0,25}\b(questions|qs|problems)\b|\b(qs|qns)\b|likely|might come|may come"
                      r"|(practice|mock|model|sample|full|whole|entire|new)\s+(question\s+)?paper|(make|create|generate|prepare|set)\b.{0,25}\bpaper")
PAPER_ASK = re.compile(r"(?i)(practice|mock|model|sample|full|whole|entire|new)\s+(question\s+)?paper|(make|create|generate|prepare|set)\b.{0,25}\bpaper")

NUM_WORDS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}
def ask_count(question, default=None):
    m = re.search(r"(?i)\b(\d{1,2}|" + "|".join(NUM_WORDS) + r")\s+(?:\w+\s+){0,2}?(?:questions?|qs|mcqs?|problems?)\b", question)
    return min(int(NUM_WORDS.get(m.group(1).lower(), m.group(1))), 15) if m else default

MAKE_SYSTEM = """You are an exam setter for a B.Tech university course. Write exactly {n} NEW exam questions on the student's topic.
- Mix the types: define or explain, compare, and one numerical or design question when the topic allows it.
- End each with its marks: [5 marks], [10 marks] or [15 marks]. More marks means a longer, multi-part question.
- Each question must be self-contained: give every number and fact needed. Invent your own scenario, and keep numerical data consistent and solvable.
- Format each as 'Q1. ...'. Give no answers."""

def mock_paper(question, profile):                           # a whole paper: layout from the latest stored paper, one new question per slot
    rows = json.loads(PAPER_FILE.read_text(encoding="utf-8"))
    if not rows:
        raise RuntimeError(f"No past-paper questions found in {PAPER_FILE}")
    subjects = sorted({r["subject"] for r in rows})
    subject = next((s for s in subjects if s.lower() in question.lower()), subjects[0])
    year = max(r["year"] for r in rows if r["subject"] == subject)
    layout = defaultdict(lambda: defaultdict(list))          # group -> question number -> marks of each part
    for r in rows:
        if r["subject"] == subject and r["year"] == year:
            layout[r["group"]][r["q"]].append(int(r["marks"]))

    hits = retrieval._ranked(f"{subject} unit content", profile["department"], profile["semester"])
    syllabus_hits = [c for score, _, c in hits if c["category"] == "syllabus"]
    if not syllabus_hits:
        raise RuntimeError(f"No syllabus content found for {subject}")
    top = syllabus_hits[0]                      # best syllabus match, then its page and the next
    texts = [t for t, m in retrieval.all_chunks() if m["category"] == "syllabus" and m["url"] == top["url"]
             and top["page"] <= m["page"] <= top["page"] + 1 and retrieval.visible(m, "student", profile)]
    units, extra = {}, ""
    for t in texts:                                          # "Unit: 3; Content: ..." lines, and the unlabelled text after them
        for num, body in re.findall(r"Unit: ?(\d+)\.?; ?Content: ([^\n]*?)(?=; ?Hrs|\n|$)", t):
            units[num] = (units.get(num, "") + " " + body).strip()
        if "Unit:" not in t and not extra:
            extra = re.split(r"(?i)text ?book", t)[0].replace("Document: CSE B.Tech syllabus (syllabus)\n", "")[:700]
    topics = [f"Unit {u}: {b[:450]}" for u, b in sorted(units.items())] + ([f"Further units: {extra}"] if extra else [])
    topics = topics or texts[:1]

    print(f"PRACTICE PAPER: {subject}\n")
    done, n = [], 0
    for g in sorted(layout):
        qs = layout[g]
        first = qs[min(qs)]
        if len(qs) == 1 and sum(first) >= 5:                 # one question worth many marks = a set of 1-mark items (e.g. ten fill-in-the-blanks)
            items = [1] * sum(first)
        elif max(first) <= 2:                                # short parts: each part is a question
            items = [m for q in sorted(qs) for m in qs[q]]
        else:                                                # one question per number, marks added up
            items = [sum(qs[q]) for q in sorted(qs)]
        marks, parts = items[0], max(1, -(-items[0] // 5))   # one part per 5 marks
        size = ("A fill in the blank or a one-sentence question." if marks <= 2
                else "A full exam question with no sub-parts." if parts == 1
                else f"A full exam question with at most {parts} parts, (a), (b), (c) on the same line.")
        system = (f"You are setting a {subject} university exam (B.Tech, MAKAUT style). Write ONE new exam question worth {marks} marks about the topic you are given. "
                  f"Pick one specific concept from the topic and test only that. {size} It must be self-contained: give every number and fact needed. "
                  "Use standard textbook terminology. Output only the question: no numbering, no marks, no answer.")
        print(f"Group {g}  ({len(items)} questions x {marks} mark{'s' if marks != 1 else ''})")
        for i in range(len(items)):
            for attempt in range(2):                         # a repeated question: retry once with the next unit
                topic = topics[(n + attempt) % len(topics)]
                text = generate(system, f"Topic: {topic}\n\nQuestions already in this paper (do not repeat their concept):\n" + "\n".join(done[-8:]),
                                max_tokens=60 if marks <= 2 else 220 if marks <= 5 else 350)
                text = re.sub(r"^[\s\-*•]*(?:\d+[.)]\s*)?", "", " ".join(text.split()))
                if marks <= 2 and "?" in text:               # one-line questions end at the question mark (drops a leaked answer)
                    text = text[:text.index("?") + 1]
                if not any(difflib.SequenceMatcher(None, text.lower(), d.lower()).ratio() > 0.7 for d in done):
                    break
            n += 1
            done.append(text)
            print(f"Q{n}. {text} [{marks} mark{'s' if marks != 1 else ''}]")
        print()
    print(f"(Layout follows the {year} paper. Questions are AI-generated, so check them against your notes or textbook.)")
    return True

def practice(question, profile):
    if PAPER_ASK.search(question):                           # the whole paper
        return mock_paper(question, profile)
    dept, sem = profile["department"], profile["semester"]
    mode = ("quiz" if re.search(r"(?i)quiz|mcq|test me", question)
            else "past" if re.search(r"(?i)previous|past|old (papers|questions)|asked|likely|might come|may come|important", question) else "make")
    if mode == "quiz":                                       # quizzes have their own section
        print("Quizzes have their own section. Open the Quiz section and pick your topic there."); return True
    asked = ask_count(question)                              # None if the student gave no number
    n = asked or 3
    topic = re.sub(r"(?i)\b(practi[cs]e|questions?|quiz(zes)?|mcqs?|qs|qns|make|give|me|hard|tough|difficult|important|likely|on|from|about|previous|past|old|papers?|mock|sample|model|test|year|a|an|the|some|som|pl[sz]|please|\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", " ", question).strip() or question
    hits = sorted(retrieval._ranked(topic, dept, sem) + retrieval._ranked(question, dept, sem), key=lambda h: -h[0])
    pick = lambda cat, lo, k: list(dict.fromkeys(c["text"] for s, _, c in hits if c["category"] == cat and s >= lo))[:k]
    papers, notes, syl = pick("paper", 0.1, asked or 6), pick("notes", NOTES_MIN, 3), pick("syllabus", SYLLABUS_MIN, 1)
    if len(papers) < 3 and mode == "past":                   # little or no topic match: all visible past papers, most marks first
        allp = [t for t, m in retrieval.all_chunks() if m["category"] == "paper" and retrieval.visible(m, "student", profile)]
        papers = sorted(allp, key=lambda t: -int((re.search(r"Question \d+ \((\d+) marks\)", t) or [0, 0])[1]))[:asked or 8]
    if not (papers or notes or syl) and not belongs_to_dept(topic, dept):
        print(OUT_OF_SCOPE); return True
    if mode == "past" and papers:                            # past questions are shown as stored, no model rewriting
        print("\n\n".join(re.sub(r"^Document:.*\n", "", t) for t in papers))
        print("\n(Based on your past papers. Read from scanned papers, so small errors are possible.)")
        return True
    ctx = "\n\n".join(["NOTES:\n" + t[:600] for t in notes] + ["SYLLABUS:\n" + t[:700] for t in syl])
    print(generate(MAKE_SYSTEM.format(n=n), f"Student request: {question}\n\n{ctx}", max_tokens=min(200 * n + 300, 2000)))
    print("\n(Based on " + ("your notes" if notes else "your syllabus" if syl else "general knowledge for your field")
          + ". Generated questions can contain mistakes; check them against your notes or textbook.)")
    return True
