import json, random

from app.agents.academic import NOTES_MIN, SYLLABUS_MIN, belongs_to_dept
from app.llm import generate
from app import retrieval

#quiz agent untested
import json, random

QUIZ_SYSTEM = """You are an exam setter. Write exactly {n} multiple-choice questions on the student's topic, using the material below where it covers the topic and standard textbook knowledge where it does not.
Return ONLY a JSON list with no other text. Each item: {{"question": "...", "options": ["...", "...", "...", "..."], "answer": 0, "explanation": "one sentence on why"}}, where answer is the index (0 to 3) of the one correct option.
Rules: each question tests one idea and has exactly one correct option; the wrong options are plausible but definitely wrong; no 'all of the above' or 'none of the above'; use numbers only when needed and keep them consistent."""

def quiz_context(topic, profile):
    hits = retrieval._ranked(topic, profile["department"], profile["semester"])
    pick = lambda cat, lo, k: list(dict.fromkeys(c["text"] for s, _, c in hits if c["category"] == cat and s >= lo))[:k]
    notes, syl = pick("notes", NOTES_MIN, 3), pick("syllabus", SYLLABUS_MIN, 1)
    ctx = "\n\n".join(["NOTES:\n" + t[:600] for t in notes] + ["SYLLABUS:\n" + t[:700] for t in syl])
    return ctx, ("your notes" if notes else "your syllabus" if syl else None)

def quiz_parse(text):
    try:
        items = json.loads(text[text.index("["): text.rindex("]") + 1])
    except ValueError:
        return []
    if not isinstance(items, list):
        return []
    good = []
    for it in items:
        if not isinstance(it, dict):
            continue
        try:
            opts, ans = [str(o).strip() for o in it["options"]], int(it["answer"])
            if len(opts) == 4 and all(opts) and len(set(opts)) == 4 and 0 <= ans < 4 and str(it["question"]).strip():
                order = random.sample(range(4), 4)           # shuffle, so the right answer is not tied to a letter
                good.append({"question": str(it["question"]).strip(), "options": [opts[i] for i in order],
                             "answer": order.index(ans), "explanation": str(it.get("explanation", "")).strip()})
        except (KeyError, TypeError, ValueError):
            pass
    return good

def quiz_agrees(q):                                          # the model answers its own question blind; keep it only if it matches the key
    text = q["question"] + "\n" + "\n".join(f"{'ABCD'[i]}) {o}" for i, o in enumerate(q["options"]))
    reply = generate("Answer the multiple-choice question. Reply with one letter only: A, B, C or D.", text, max_tokens=3)
    return reply.strip()[:1].upper() == "ABCD"[q["answer"]]

def make_quiz(topic, profile, n=5):
    """Returns (questions, source), or (None, None) if the topic is outside the student's field."""
    ctx, source = quiz_context(topic, profile)
    if not source and not belongs_to_dept(topic, profile["department"]):
        return None, None
    questions = []
    for _ in range(2):                                       # a second round only if some questions failed the check
        need = n - len(questions)
        text = generate(QUIZ_SYSTEM.format(n=need), f"Topic: {topic}\n\n{ctx}", max_tokens=min(300 * need + 300, 3000))
        questions += [q for q in quiz_parse(text) if quiz_agrees(q)][:need]
        if len(questions) >= n: break
    return questions, source or "general knowledge"

def show_quiz(questions):                                    # what the student sees: no answers
    for i, q in enumerate(questions, 1):
        print(f"{i}. {q['question']}")
        for letter, option in zip("ABCD", q["options"]):
            print(f"   {letter}) {option}")
        print()

def score_quiz(questions, answers):                          # answers: {"1": "B", "2": "D", ...}
    score = 0
    for i, q in enumerate(questions, 1):
        mine, right = answers.get(str(i), "").upper()[:1], "ABCD"[q["answer"]]
        score += mine == right
        print(f"Q{i}: {'correct' if mine == right else 'wrong'} (your answer {mine or '-'}, correct {right}). {q['explanation']}")
    print(f"\nScore: {score}/{len(questions)}")
    return score
