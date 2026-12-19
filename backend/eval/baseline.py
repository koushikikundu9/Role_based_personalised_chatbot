"""Baseline RAG pipeline for comparison with the current system.

This implementation follows the paper-style baseline: all-MiniLM-L6-v2,
500-character chunks with 20-character overlap, dense-only retrieval, no
reranker, no access filter, and the same LLM generation function as the main
system.
"""

import argparse
import inspect
import json
from pathlib import Path

import chromadb
from chromadb.errors import NotFoundError
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer

from app import config as c
from app.llm import generate

DB = Path(c.DATA) / "baseline_db"
NAME = "baseline_minilm"
K = 3
TEXT_KEYS = ("text", "content", "page_content", "clean_text", "body")
PAGE_KEYS = ("pages",)

_model = None
_collection = None


def model():
    global _model
    if _model is None:
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def collection():
    global _collection
    if _collection is None:
        _collection = chromadb.PersistentClient(path=str(DB)).get_collection(NAME)
    return _collection


def records(node, metadata=None):
    """Walk JSON and yield text plus scalar metadata."""
    metadata = dict(metadata or {})
    if isinstance(node, dict):
        for key, value in node.items():
            if (
                key not in TEXT_KEYS
                and isinstance(value, (str, int, float))
                and value is not None
                and len(str(value)) < 300
            ):
                metadata[key] = value
        text = next(
            (node[key] for key in TEXT_KEYS if isinstance(node.get(key), str)),
            None,
        )
        if text:
            yield text, metadata
        for key in PAGE_KEYS:
            pages = node.get(key)
            if isinstance(pages, list):
                for index, page in enumerate(pages, 1):
                    if isinstance(page, str) and page.strip():
                        yield page, {**metadata, "page": index}
        for value in node.values():
            if isinstance(value, (list, dict)) and not (
                value is node.get("pages")
            ):
                yield from records(value, metadata)
    elif isinstance(node, list):
        for value in node:
            yield from records(value, metadata)


def build():
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=20,
    )
    texts = []
    metadatas = []
    for path in (c.CLEAN_JSON, c.UPLOADS_JSON, c.PAPER_FILE):
        path = Path(path)
        if not path.exists():
            continue
        count = 0
        with path.open(encoding="utf-8") as source:
            data = json.load(source)
        for text, metadata in records(data):
            for piece in splitter.split_text(text):
                texts.append(piece)
                metadatas.append(metadata)
                count += 1
        print(f"{path.name}: {count} chunks")

    if not texts:
        raise RuntimeError("No text was found for the baseline store")

    client = chromadb.PersistentClient(path=str(DB))
    try:
        client.delete_collection(NAME)
    except NotFoundError:
        pass
    store = client.create_collection(
        NAME,
        metadata={"hnsw:space": "cosine"},
    )
    vectors = model().encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=True,
    )
    for start in range(0, len(texts), 1000):
        end = min(start + 1000, len(texts))
        store.add(
            ids=[str(index) for index in range(start, end)],
            documents=texts[start:end],
            metadatas=metadatas[start:end],
            embeddings=vectors[start:end].tolist(),
        )
    print("Baseline store:", store.count(), "chunks")
    print("Metadata keys seen:", sorted({key for m in metadatas for key in m}))


def search(question, role=None, profile=None, k=5):
    """Dense cosine top-k. Deliberately no access filter or reranking."""
    del role, profile
    query = model().encode([question], normalize_embeddings=True).tolist()
    result = collection().query(
        query_embeddings=query,
        n_results=min(k, collection().count()),
        include=["documents", "metadatas", "distances"],
    )
    return [
        {
            "text": text,
            "meta": metadata,
            **metadata,
            "score": 1.0 - distance,
        }
        for text, metadata, distance in zip(
            result["documents"][0],
            result["metadatas"][0],
            result["distances"][0],
        )
    ]


def retrieve(question, role="student", profile=None):
    """Evaluation-compatible tuple form used by eval.test_all.find."""
    return [
        (hit["score"], 0, hit)
        for hit in search(question, role, profile, k=5)
    ]


SYSTEM = """You are a university policy assistant.
Answer using ONLY the retrieved university context.
Use only explicitly supported information. If the context is insufficient, say so.
Answer in concise bullet points. End every bullet with its source as [Source: title, page].
If the answer is not in the context, reply with exactly this sentence and nothing else: I couldn't find this in the college documents.
"""

def answer(question, role="student", profile=None, **_):
    hits = search(question, role, profile, k=K)
    context = "\n\n".join(
        f"[SOURCE {index}] {hit['meta'].get('title', '')} "
        f"(page {hit['meta'].get('page', '?')})\n{hit['text']}"
        for index, hit in enumerate(hits, 1)
    )
    return generate(
        SYSTEM,
        f"RETRIEVED SOURCES:\n\n{context}\n\nQUESTION: {question}",
        max_tokens=400,
    )


def swap(module, real, fake):
    names = [name for name, value in vars(module).items() if value is real]
    for name in names:
        setattr(module, name, fake)
    return names


def run(name, only):
    from app.assistant import assistant as real_assistant
    from app.retrieval import retrieve as real_retrieve
    from eval import test_all as tests

    print(
        "patched:",
        swap(tests, real_retrieve, retrieve),
        swap(tests, real_assistant, answer),
    )
    retrieval = tests.retrieval_scores()
    rows = tests.run_tests(
        tests.TESTS + tests.POLICY_TESTS + tests.ACADEMIC_TESTS,
        only,
    )
    output = Path(__file__).resolve().parent / f"results_{name}.json"
    from eval.run_all import build_result, summary

    output.write_text(
        json.dumps(
            build_result(rows, [], retrieval),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    existing = [
        saved
        for saved in ("gemini", name)
        if (output.parent / f"results_{saved}.json").exists()
    ]
    summary(*existing)


def probe():
    from app.retrieval import retrieve as real_retrieve
    from eval import test_all as tests

    data = json.load(open(c.CLEAN_JSON, encoding="utf-8"))
    first = data[0] if isinstance(data, list) else next(iter(data.items()))
    print("clean json:", type(data).__name__, len(data), "\n", str(first)[:500])
    print(
        "\nreal retrieve output:",
        str(real_retrieve("ragging punishment", "student", None)[:1])[:600],
    )
    print("\nfind():\n", inspect.getsource(tests.find))


def main():
    parser = argparse.ArgumentParser(
        description="Build and run the paper-style baseline comparison."
    )
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--name", default="baseline")
    parser.add_argument("--only", nargs="*", default=None)
    args = parser.parse_args()
    if args.build:
        build()
    if args.probe:
        probe()
    if args.run:
        run(args.name, args.only)


if __name__ == "__main__":
    main()
