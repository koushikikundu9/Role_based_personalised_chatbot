import json
import re
from functools import lru_cache

from app.config import DB_PATH, EMBED_MODEL, NAME

ALLOWED = {"student": ["all"], "teacher": ["all", "teacher"]}
LOW_CONFIDENCE = 0.1

_client = None
_collection = None
_model = None
_reranker = None
vectorizer = None
bm25 = None
all_ids = None
chunks = None


def get_collection():
    global _client, _collection
    if _collection is None:
        import chromadb

        if not DB_PATH.exists():
            raise FileNotFoundError(f"Chroma store not found: {DB_PATH}")
        _client = chromadb.PersistentClient(path=str(DB_PATH))
        _collection = _client.get_collection(NAME)
    return _collection


def reset_store():
    global _client, _collection, _model, _reranker
    global vectorizer, bm25, all_ids, chunks
    _client = None
    _collection = None
    _model = None
    _reranker = None
    vectorizer = None
    bm25 = None
    all_ids = None
    chunks = None
    _ranked.cache_clear()


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(EMBED_MODEL)
    return _model


def get_reranker():
    global _reranker
    if _reranker is None:
        import torch
        from sentence_transformers import CrossEncoder

        device = "cuda" if torch.cuda.is_available() else "cpu"
        _reranker = CrossEncoder(
            "BAAI/bge-reranker-base", max_length=512, device=device
        )
    return _reranker


def build_sparse(k1=1.5, b=0.75):
    global vectorizer, bm25, all_ids, chunks
    import numpy as np
    from sklearn.feature_extraction.text import CountVectorizer

    data = get_collection().get(include=["documents", "metadatas"])
    if not data["documents"]:
        raise RuntimeError("Chroma store contains no documents")
    texts = [
        f"{meta['url'].split('/')[-1]} {text}"
        for text, meta in zip(data["documents"], data["metadatas"])
    ]
    vectorizer = CountVectorizer(stop_words="english")
    tf = vectorizer.fit_transform(texts).tocoo()
    n = len(texts)
    lengths = np.bincount(tf.row, weights=tf.data, minlength=n)
    df = np.bincount(tf.col, minlength=tf.shape[1])
    idf = np.log(1 + (n - df + 0.5) / (df + 0.5))
    average_length = lengths.mean()
    if average_length == 0:
        raise RuntimeError("Chroma store contains no searchable terms")
    norm = k1 * (1 - b + b * lengths[tf.row] / average_length)
    weights = tf.astype(float)
    weights.data = idf[tf.col] * tf.data * (k1 + 1) / (tf.data + norm)
    bm25 = weights.tocsc()
    all_ids = data["ids"]
    chunks = dict(zip(data["ids"], zip(data["documents"], data["metadatas"])))
    _ranked.cache_clear()
    return vectorizer, bm25, all_ids, chunks


def _ensure_sparse():
    if vectorizer is None or bm25 is None or all_ids is None or chunks is None:
        build_sparse()


def all_chunks():
    _ensure_sparse()
    return chunks.values()


def visible(meta, role, profile=None):
    if role not in ALLOWED:
        raise ValueError("Unknown role")
    if meta.get("access") not in ALLOWED[role]:
        return False
    if role == "teacher":
        return True
    profile = profile or {}
    return (
        meta.get("department") in ("all", profile.get("department"))
        and meta.get("semester") in ("all", str(profile.get("semester")))
    )


def where_for(role, profile=None):
    if role not in ALLOWED:
        raise ValueError("Unknown role")
    clauses = [{"access": {"$in": ALLOWED[role]}}]
    if role == "student":
        profile = profile or {}
        clauses += [
            {"department": {"$in": ["all", profile.get("department") or "all"]}},
            {"semester": {"$in": ["all", str(profile.get("semester") or "all")]}},
        ]
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def sparse_search(question, n=50, role="student", profile=None):
    import numpy as np

    _ensure_sparse()
    columns = vectorizer.transform([question]).indices
    scores = np.asarray(bm25[:, columns].sum(axis=1)).ravel()
    found = []
    for index in np.argsort(-scores):
        if scores[index] <= 0:
            break
        if visible(chunks[all_ids[index]][1], role, profile):
            found.append(all_ids[index])
            if len(found) == n:
                break
    return found


def rank(question, context=None, role="student", n=50, profile=None):
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer

    if role not in ALLOWED:
        raise ValueError("Unknown role")
    _ensure_sparse()
    collection = get_collection()
    context = context or {
        "search_query": question,
        "keywords": [],
        "document_type": None,
    }
    access = where_for(role, profile)
    prefix = "Represent this sentence for searching relevant passages: "
    queries = list(dict.fromkeys([question, context["search_query"]]))
    query_vectors = get_model().encode(
        [prefix + query for query in queries], normalize_embeddings=True
    )
    total = collection.count()
    if not total:
        return []

    rankings = []
    hits = collection.query(
        query_embeddings=query_vectors.tolist(),
        n_results=min(n, total),
        where=access,
        include=[],
    )
    rankings += hits["ids"]
    if context.get("document_type"):
        hits = collection.query(
            query_embeddings=query_vectors.tolist(),
            n_results=min(max(1, n // 2), total),
            where={
                "$and": [
                    {"category": context["document_type"]},
                    access,
                ]
            },
            include=[],
        )
        rankings += hits["ids"]
    rankings.append(
        sparse_search(
            question + " " + context["search_query"], n, role, profile
        )
    )

    fused = {}
    for ranking in rankings:
        for position, identifier in enumerate(ranking, 1):
            fused[identifier] = fused.get(identifier, 0) + 1 / (60 + position)
    top = sorted(fused, key=fused.get, reverse=True)[: n + n // 2]
    if not top:
        return []
    live = collection.get(ids=top, include=["metadatas"])
    allowed = {
        identifier
        for identifier, meta in zip(live["ids"], live["metadatas"])
        if visible(meta, role, profile)
    }
    top = [identifier for identifier in top if identifier in allowed]
    if not top:
        return []

    texts = [chunks[identifier][0] for identifier in top]
    metadatas = [chunks[identifier][1] for identifier in top]
    documents = [
        f"File: {meta['url'].split('/')[-1]}\n{text}"
        for text, meta in zip(texts, metadatas)
    ]
    pairs = [(question, document) for document in documents]
    rewritten = context["search_query"] != question
    if rewritten:
        pairs += [
            (context["search_query"], document) for document in documents
        ]
    scores_all = get_reranker().predict(pairs, batch_size=32)
    scores = (
        np.maximum(scores_all[: len(documents)], scores_all[len(documents) :])
        if rewritten
        else scores_all
    )
    matrix = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True
    ).fit_transform(texts + [question])
    char_scores = (matrix[:-1] @ matrix[-1].T).toarray().ravel()
    results = [
        (float(score), float(char_score), {"text": text, **meta})
        for score, char_score, text, meta in zip(
            scores, char_scores, texts, metadatas
        )
    ]
    return sorted(results, key=lambda result: result[0], reverse=True)


def build_context(question, student=None):
    from app.llm import generate

    categories = sorted(
        {
            meta["category"]
            for meta in get_collection().get(include=["metadatas"])["metadatas"]
            if meta.get("category")
        }
    )
    examples = """
Question: wen is the libary open
{"document_type":null,"entities":["Library"],"keywords":["library","opening hours","timing"],"search_query":"Library opening hours"}

Question: what is the notice about stream change
{"document_type":"notice","entities":["stream change"],"keywords":["stream change","department transfer"],"search_query":"Notice on stream change"}

Question: notes for os
{"document_type":null,"entities":["Operating Systems"],"keywords":["operating systems","notes","study material"],"search_query":"Operating Systems study notes"}
"""
    system = (
        "Analyse a question sent to a college assistant. Reply with one "
        "line of JSON with keys document_type, entities, keywords, "
        "search_query.\n"
        f"document_type must be one of {categories} or null if unsure. "
        "entities are the named things the question is about, such as a "
        "policy, department, subject, scheme or event. Fix spelling and use "
        "formal wording in search_query. Keep names, numbers and dates "
        "unchanged. Do not answer or add facts. The examples show the format "
        "only.\n"
        + examples
    )
    if student:
        system += (
            f"\nThe student is in {student['department']}, semester "
            f"{student['semester']}; use this only if needed."
        )
    context = {
        "original_query": question,
        "document_type": None,
        "entities": [],
        "keywords": [],
        "search_query": question,
    }
    reply = generate(system, f"Question: {question}", max_tokens=110)
    try:
        data = json.loads(re.search(r"\{.*\}", reply, re.S).group())
    except (AttributeError, ValueError):
        return context
    if data.get("document_type") in categories:
        context["document_type"] = data["document_type"]
    for key, limit in (("entities", 4), ("keywords", 6)):
        value = data.get(key)
        if isinstance(value, list):
            context[key] = [
                item.strip()
                for item in value
                if isinstance(item, str) and 0 < len(item.strip()) <= 60
            ][:limit]
    new_query = data.get("search_query")
    allowed_numbers = set(re.findall(r"\d+", question))
    if (
        isinstance(new_query, str)
        and new_query.strip()
        and not set(re.findall(r"\d+", new_query)) - allowed_numbers
        and len(new_query) <= len(question) + 100
    ):
        context["search_query"] = new_query.strip()
    return context


def title_candidates(question, role="student", profile=None, per_doc=4, max_docs=3):
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

    _ensure_sparse()
    doc_text, doc_meta = {}, {}
    for _, meta in chunks.values():
        doc_text.setdefault(
            meta["url"],
            (meta["title"] + " " + meta["url"].split("/")[-1]).lower(),
        )
        doc_meta.setdefault(meta["url"], meta)
    words = [
        word
        for word in re.findall(r"[a-z0-9]+", question.lower())
        if len(word) > 3 and word not in ENGLISH_STOP_WORDS
    ]
    hits = {}
    for word in words:
        urls = [url for url, text in doc_text.items() if word in text]
        if len(urls) > 8:
            continue
        for url in urls:
            if visible(doc_meta[url], role, profile):
                hits[url] = hits.get(url, 0) + 1
    query_vector = get_model().encode(
        ["Represent this sentence for searching relevant passages: " + question],
        normalize_embeddings=True,
    ).tolist()
    found = []
    for url in sorted(hits, key=hits.get, reverse=True)[:max_docs]:
        result = get_collection().query(
            query_embeddings=query_vector,
            n_results=per_doc,
            where={"$and": [{"url": url}, where_for(role, profile)]},
            include=[],
        )
        found += [identifier for identifier in result["ids"][0] if identifier not in found]
    return found


def retrieve(question, role="student", profile=None):
    plain = rank(question, None, role, profile=profile)
    if plain and plain[0][0] >= LOW_CONFIDENCE:
        return plain
    rewritten = rank(
        question, build_context(question), role, profile=profile
    )
    return rewritten or plain


@lru_cache(maxsize=64)
def _ranked(question, department, semester):
    profile = (
        {"department": department, "semester": semester}
        if department and semester
        else None
    )
    return rank(question, None, "student", n=100, profile=profile)


def search(question, profile, category, k):
    profile = profile or {}
    hits = _ranked(
        question, profile.get("department"), profile.get("semester")
    )
    return [hit for hit in hits if hit[2].get("category") == category][:k]


def in_scope(question, profile):
    from app.config import NOTES_MIN, SYLLABUS_MIN

    for category, threshold in (
        ("notes", NOTES_MIN),
        ("syllabus", SYLLABUS_MIN),
    ):
        hits = search(question, profile, category, 1)
        if hits and hits[0][0] >= threshold:
            return True
    return False
