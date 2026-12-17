import re

_STOP = set(
    """this that with from have were they their which what when where about there these those will
 would should could been being also than then into over under only some such each other documents document
 available information evidence state states stated provide provides college stcet according following
 include includes including""".split()
)

GREETING = re.compile(
    r"^\W*(hi|hello|hey)(?:\s+there)?\W*$|"
    r"^\W*good\s+(morning|afternoon|evening)\W*$",
    re.I,
)
ABOUT_BOT = re.compile(
    r"what (all )?can you (do|help)|who are you|how can you help|"
    r"what do you do|^\W*help\W*$",
    re.I,
)
OUT_OF_SCOPE = (
    "That doesn't look like part of your field of study, so I can't help with it here. "
    "Try a topic from your subjects, or ask the college assistant about college matters."
)
REFUSAL = "The available documents do not provide enough information."


def cited_numbers(answer):
    numbers = {int(number) for number in re.findall(r"\bE(\d+)\b", answer)}
    for start, end in re.findall(r"E(\d+)\]?\s*[-–]\s*\[?E?(\d+)", answer):
        numbers.update(range(int(start), int(end) + 1))
    return numbers


def _words(text):
    return {
        word[:5]
        for word in re.findall(
            r"[a-z0-9]{4,}", re.sub(r"\[E\d+\]", " ", text).lower()
        )
        if word not in _STOP
    }


def grounding(answer, evidence):
    answer_words = _words(answer)
    return (
        len(answer_words & _words(evidence)) / len(answer_words)
        if answer_words
        else 0.0
    )


def is_refusal(answer):
    refusal_start = re.compile(
        r"^\W*(none of the|no (information|mention|document)|the "
        r"(available |provided )?documents? (do(es)? not|don't)|i "
        r"(could not|couldn't|cannot|can't) find|there is no)",
        re.I,
    )
    negative = re.compile(r"\b(not|no|cannot|can't|couldn't|unable)\b|n't", re.I)
    source = re.compile(
        r"\b(provided|given|available|supplied) (evidence|context|documents?|information)\b"
        r"|\bthe (evidence|context)\b|\bcollege documents\b",
        re.I,
    )
    answer = answer.strip()
    first = re.split(r"(?<=[.!?])\s", answer, maxsplit=1)[0]
    return bool(
        refusal_start.search(answer[:80])
        or (negative.search(first) and source.search(first))
        or (
            "do not provide enough information" in answer.lower()
            and len(answer) < 250
        )
    )
