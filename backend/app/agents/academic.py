import re
from datetime import date

from app.agents.common import (
    ABOUT_BOT,
    GREETING,
    OUT_OF_SCOPE,
    _words,
    cited_numbers,
    grounding,
)
from app.config import NOTES_MIN, SYLLABUS_MIN
from app.llm import generate
from app.retrieval import in_scope, search

# ---- routing ----
COLLEGE_WORDS = re.compile(
    r"\b(fees?|routine|time ?table|exam dates?|calendar|holiday|admission|scholarship|ragging|"
    r"policy|hostel|placement|mentor\w*|leave|attendance|principal|notice)\b", re.I)
ACADEMIC_WORDS = re.compile(
    r"\b(explain|summari[sz]e|summary|example|define|derive|difference between|"
    r"why does|how does|revise|notes)\b", re.I)

def route(question, profile):
    if (
        COLLEGE_WORDS.search(question)
        or ABOUT_BOT.search(question)
        or GREETING.search(question)
    ):
        return "college"
    return "academic" if ACADEMIC_WORDS.search(question) or in_scope(question, profile) else "college"

# ---- the field check: its own call, YES or NO only ----
DEPT_NAMES = {"CSE": "Computer Science and Engineering", "IT": "Information Technology",
              "ECE": "Electronics and Communication Engineering", "EE": "Electrical Engineering",
              "AIML": "Artificial Intelligence and Machine Learning"}
DEPT_FIELDS = {
    "CSE": "programming, data structures and algorithms, operating systems, databases, computer networks, "
           "computer architecture, software engineering, theory of computation, compilers, AI and machine learning, discrete mathematics",
    "IT": "programming, data structures, databases, networks, web and mobile development, information security, "
          "cloud computing, software engineering, data science, operating systems",
    "ECE": "analog and digital electronics, signals and systems, communication systems, VLSI, microprocessors, "
           "electromagnetic theory, control basics, embedded systems",
    "EE": "circuit theory, electrical machines, power systems, power electronics, control systems, "
          "measurements, electrical drives",
    "AIML": "machine learning, deep learning, data structures and algorithms, probability and statistics, "
            "linear algebra, data mining, natural language processing, computer vision, databases"}
COMMON = ("engineering mathematics, physics, chemistry, basic electrical and electronics, "
          "programming basics, technical communication")

def belongs_to_dept(question, dept):
    name = DEPT_NAMES.get(dept, dept)
    system = (f"You check whether a question belongs to the B.Tech {name} course.\n"
              f"Fields of {dept}: {DEPT_FIELDS.get(dept, name)}.\nAlso allowed: {COMMON}.\n"
              "Everything else is NO: other engineering branches (mechanical, civil, chemical), biology, medicine, "
              "history, geography, literature, languages, cooking, sports, entertainment, daily life, general knowledge.\n"
              "Examples: 'what is Ohm's law' YES; 'how does a diesel engine work' NO; 'explain photosynthesis' NO; "
              "'capital of France' NO; 'write a poem' NO.\nReply with one word: YES or NO.")
    return generate(system, question, max_tokens=3).strip().upper().startswith("YES")

# ---- prompts ----
NOT_COLLEGE = ('Never state college rules, fees, dates, results or policies; for those reply exactly: '
               '"This is a question for the college assistant."')

NOTES_SYSTEM = f"""You are the STCET study assistant. Use the student's NOTES.
Write the answer in exactly these two parts:
FROM YOUR NOTES: 2 to 5 '-' bullets. Use only what the notes say, and end every bullet with its label, like [E2]. Copy formulas and definitions exactly as the notes give them.
EXAMPLE (general knowledge, not from your notes): one short example, with no labels and no numbers that you cannot justify. Leave this part out if no example is needed.
If the notes do not cover the question, say only "Your notes do not cover this yet."
{NOT_COLLEGE}
Format example:
FROM YOUR NOTES:
- Safety stock is extra inventory kept to cover uncertain demand [E1].
- Reorder level is the stock level at which a new order is placed [E2].
EXAMPLE (general knowledge, not from your notes): A shop keeps 20 extra packets of rice in case a delivery is late."""

SYLLABUS_SYSTEM = f"""You are the STCET syllabus assistant. Answer the student's exact question using only the SYLLABUS excerpt provided.

RULES:
1. Treat the excerpt as evidence, not as a complete syllabus unless it explicitly presents the complete curriculum.
2. For "What is my syllabus?" or a similar curriculum question, return only a plain list of subject names explicitly present in the excerpt. Do not add descriptions, course codes, explanations, examples, key points, formulas, or extra commentary.
3. If the excerpt is clearly partial, say that it contains the courses shown in this excerpt and do not claim that the list is complete.
4. Do not invent courses, course codes, topics, semester/program details, or administrative facts.
5. Do not add generic analogies, examples, or "Formulas" sections unless the question asks for an example or the excerpt explicitly contains formulas.
   Never add an Example heading or illustrative example for a syllabus-overview question such as "What is my syllabus?".
6. Keep the answer under 350 words. Use plain headings only when they improve readability.
7. For a syllabus overview, use this exact structure:
   Subjects:
   - Subject name
   - Subject name
   Do not add any text before or after the list.
8. For a topic-explanation question, use Overview, Key points, and Example only when useful. Keep examples tied to the excerpt.
9. Never use [E1] style labels.
10. If the excerpt does not support the answer, say so briefly rather than filling the gap.
11. If a course code is absent from the excerpt, omit the code; do not add labels such as "uncoded in excerpt".
{NOT_COLLEGE}"""

SYLLABUS_OVERVIEW = re.compile(
    r"\b(?:what is|show|list|give|tell me)\b.*\b(?:my|the)?\s*(?:syllabus|subjects)\b"
    r"|^\W*(?:my|the)\s+syllabus\W*$",
    re.I,
)

def general_system(dept):
    name = DEPT_NAMES.get(dept, dept)
    return f"""You are the STCET study assistant for a B.Tech {name} student. This topic is not in their notes or syllabus.
1. Begin with exactly this line: "This topic is not listed in your syllabus or notes, but it is relevant to your {name} course. This explanation comes from general knowledge, so check it against your textbook."
2. Then give short notes with headings and '-' bullets: definition, key points, one example, formulas if any. Be accurate; leave out any detail you are unsure of.
3. {NOT_COLLEGE}
4. Do not use [E1] style labels."""

def study_mode(question):
    if re.search(r"summar|revise|overview", question, re.I):
        return "Summarise the topic as short bullets under clear headings."
    return "Explain the idea simply, then give one short example."

def print_study(text):
    print(text)
    if not text.rstrip().endswith((".", "!", "?", ")", "`", "*")):
        print("\n(This answer was cut short. Ask about a narrower part of the topic.)")

HAS_LABEL = re.compile(r"\[[A-Za-z]{0,3}\d+\]")

def tag_unsupported(answer, evidence, question, min_ratio=0.5):
    """Lines with a label whose words are not in the notes get marked as general knowledge."""
    ev, out = _words(evidence), []
    for line in answer.splitlines():
        new = _words(line) - _words(question)
        if (HAS_LABEL.search(line) and "not from your notes" not in line
                and new and len(new & ev) / len(new) < min_ratio):
            line = HAS_LABEL.sub("", line).rstrip() + "  (general knowledge, not from your notes)"
        out.append(line)
    return "\n".join(out)

# ---- the agent: notes -> syllabus -> own field -> refuse ----
def academic_agent(question, profile):
    today = f"\nToday is {date.today():%d/%m/%Y}."
    task = f"Task: {study_mode(question)}\n\nQuestion: {question}"
    topic = re.sub(r"(?i)\b(explain|what|is|are|how|does|do|define|describe|summari[sz]e|summary|revise|notes|about|me|the|a|an|of|difference between)\b", " ", question).strip() or question
    
    notes = [h for h in search(topic, profile, "notes", 6) if h[0] >= NOTES_MIN]
    if notes:                                                   # level 1: notes
        evidence = "\n\n".join(f"[E{i}]\nSubject: {c.get('subject')}\nSource: {c['title']}\nPage: {c['page']}\nContent:\n{c['text']}"
                               for i, (_, _, c) in enumerate(notes, 1))
        answer = tag_unsupported(generate(NOTES_SYSTEM + today, f"Notes:\n{evidence}\n\n{task}", max_tokens=500), evidence, question)
        labels = {int(x) for x in re.findall(r"\[[A-Za-z]{0,3}(\d+)\]", answer)}     # [E2], [LO1], [2] ...
        used = sorted(n for n in labels | cited_numbers(answer) if 1 <= n <= len(notes))
        from_notes = bool(used) or grounding(answer, evidence) >= 0.6
        if from_notes:
            shown = used or [1, 2][:len(notes)]                 # no labels: show the two closest pages
            subjects = sorted({notes[n - 1][2].get("subject") or "your notes" for n in shown})
            print(f"Answer from your notes ({', '.join(subjects)}):\n")
        else:
            print("Your notes don't cover this exactly, so this is a general explanation, not taken from them:\n")
        print(answer)
        if from_notes:
            print("\nFrom your notes:" if used else "\nClosest notes pages:")
            seen = set()
            for n in shown:
                c = notes[n - 1][2]
                if (c["url"], c["page"]) not in seen:
                    seen.add((c["url"], c["page"]))
                    print(f"[E{n}] {c.get('subject')} - {c['title']} (page {c['page']})")
        return

    syl = [h for h in search(topic, profile, "syllabus", 4) if h[0] >= SYLLABUS_MIN][:3]
    if syl:                                                     # level 2: syllabus
        scope = "\n\n".join(f"Subject: {c.get('subject')}\nSyllabus text:\n{c['text']}" for _, _, c in syl)
        pages = ", ".join(str(p) for p in sorted({c["page"] for _, _, c in syl}))
        profile_context = (
            f"Student context: department {profile.get('department')}, "
            f"semester {profile.get('semester')}."
            if profile
            else "Student context is not available."
        )
        answer = generate(
            SYLLABUS_SYSTEM + today,
            f"{profile_context}\n\nSyllabus excerpt:\n{scope}\n\n{task}",
            max_tokens=700,
        )
        if SYLLABUS_OVERVIEW.search(question):
            print(answer.strip())
            return
        print("Syllabus information from the available excerpt. Check the official syllabus for the complete curriculum.\n")
        print_study(answer)
        print(f"\nScope taken from: {syl[0][2]['title']} (page {pages})")
        return

    dept = (profile or {}).get("department")                    # level 3: own field, else level 4: refuse
    if dept and belongs_to_dept(question, dept):
        print_study(generate(general_system(dept) + today, task, max_tokens=800))
    else:
        print(OUT_OF_SCOPE)
