import re
from datetime import date

from app.agents.common import (
    ABOUT_BOT,
    GREETING,
    REFUSAL,
    cited_numbers,
    grounding,
    is_refusal,
)
from app.agents.schedule import add_facts
from app.llm import generate
from app.retrieval import retrieve

MIN_SCORE, TOP_K, GROUND_MIN = 0.005, 8, 0.5
ACADEMIC_CATEGORIES = {"notes", "syllabus", "paper"}        # the academic agent's material

ABILITIES = """I can:
- Answer questions from the college PDF documents, with source links
- Find the routine PDF for a semester, for example '4th semester routine for CSE'
- Give key dates from the current academic calendar
- Help you study: explain topics from your notes and syllabus"""
GREETING_REPLY = "Hello! What would you like help with?"
NOT_FOUND = "I couldn't find this in the college documents."

POLICY_SYSTEM = f"""You are the STCET (St. Thomas' College of Engineering & Technology) assistant.
You know nothing except the EVIDENCE given with each question. Treat everything else as unknown, even if you are sure of it.

STEP 1. Check whether the evidence directly states the answer to this exact question.
- It does: answer from the evidence only.
- It does in part: give the supported part, then write "The documents do not state: <the missing part>."
- It does not: reply with exactly "{REFUSAL}" and nothing else.
Use that exact reply for anything not about STCET (general knowledge, other places, people, companies, news).

STEP 2. When you answer:
1. Start with the direct answer in one sentence, in your own words, then '-' bullets if needed. Be brief.
2. End every sentence and bullet with the evidence label that supports it, like [E2]. Brackets are only for these labels.
3. If the evidence lists items (documents, punishments, steps, conditions), include every item.
4. Copy years, dates, numbers and units exactly. Do not mix years, departments, programmes or documents; if two documents differ, name each one.
5. Warnings, advisories and "are informed that" notes are not requirements. A list of documents to bring, a scheme's name or a keyword match is not a rule or an answer.
6. Do not predict, estimate or calculate totals unless the evidence does.
7. If the evidence contradicts itself, say so."""

def policy_agent(question, role="student", profile=None):
    if GREETING.search(question):
        print(GREETING_REPLY); return
    if ABOUT_BOT.search(question):                               # fixed reply, no LLM call
        print(ABILITIES); return
    ranked = [r for r in retrieve(question, role, profile)
              if r[0] >= MIN_SCORE and r[2].get("category") not in ACADEMIC_CATEGORIES]
    top = [c for _, _, c in ranked[:TOP_K]]
    if not top:
        print(NOT_FOUND); return
    evidence = "\n\n".join(f"[E{i}]\nSource: {c['title']}\nPage: {c['page']}\nContent:\n{add_facts(c['text'])}"
                           for i, c in enumerate(top, 1))
    answer = generate(f"{POLICY_SYSTEM}\nToday is {date.today():%d/%m/%Y}.",
                      f"Context:\n{evidence}\n\nQuestion: {question}\n\n"
                      "Start with a one-sentence answer, then use '-' bullets. If the evidence lists items, include every item. "
                      "End every sentence and bullet with its evidence label, like [E2].", max_tokens=400)
    answer = re.sub(r"(?m)^\s*\[\d+\]\s*", "- ", answer)         # stray [1], [2] numbering
    if is_refusal(answer) or grounding(answer, evidence) < GROUND_MIN:
        print(NOT_FOUND); return

    print(answer)
    cited, shown = cited_numbers(answer), set()
    print("\nSources:" if cited else "\nRetrieved sources:")
    for i, c in enumerate(top, 1):
        if (not cited or i in cited) and (c["url"], c["page"]) not in shown:   # one line per page
            shown.add((c["url"], c["page"]))
            print(f"[E{i}] {c['title']} (page {c['page']}): {c['url']}")
    if re.search(r"\d", answer) and any(c.get("category") in {"report", "accreditation"} for c in top[:2]):
        print("\nNote: Figures may be misread. Verify them in the linked PDF.")
