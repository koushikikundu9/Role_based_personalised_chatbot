# Campus Assistance: Core RAG System

This repository contains a working document-grounded assistant core and a
Streamlit portal prototype. The current project objective is to prove that the
core RAG system retrieves the right evidence, answers from that evidence, cites
its sources, refuses unsupported questions, and applies document access rules.
Authentication, RBAC, relational persistence, and chat history are later
features and are not yet demonstrated.

## Current scope

The core system is:

1. Extract PDF/DOCX text and OCR where needed.
2. Clean and deduplicate documents.
3. Split text into overlapping chunks.
4. Embed chunks with `BAAI/bge-small-en-v1.5`.
5. Store chunk text, embeddings, and access metadata in ChromaDB.
6. Retrieve candidates using dense cosine search and BM25.
7. Fuse rankings and rerank candidates with `BAAI/bge-reranker-base`.
8. Send only retrieved evidence to an LLM.
9. Return a grounded answer with source links or refuse when evidence is
   insufficient.

The FastAPI backend is the core server. Streamlit is a separate presentation
layer. The current frontend JSON store is a temporary prototype, not a
relational database.

## Why FastAPI and Streamlit?

FastAPI is the server-side boundary for document retrieval, authorization,
ingestion, and LLM calls. Streamlit is the browser-facing UI. They are separate
because the UI should not load embedding models, access the vector database, or
hold the backend key. The frontend sends chat requests to FastAPI; the backend
performs retrieval and returns the answer.

For the core RAG demonstration, FastAPI and Streamlit are not both required
for every test. The retrieval and answer tests can run directly against the
backend modules, while Streamlit is needed only to demonstrate the user-facing
flow.

## Why are two databases used?

The target full application uses two different data stores for two different
jobs:

- **ChromaDB** stores document chunks, embeddings, and access metadata. It is
  used for semantic retrieval.
- **A relational database** should store users, roles, class membership,
  uploads, quizzes, attempts, and chat history. It is used for transactional
  application records.

The repository currently has ChromaDB but does not yet have a real relational
database. `frontend/data/store.json` is a temporary demo store and should not
be presented as a relational database or as a completed authentication system.

## Chunking strategy

The ingestion code in `backend/ingest/build_store.py` uses:

- A target chunk size of 380 tokens.
- A hard maximum of 430 tokens.
- Approximately 60 tokens of overlap.
- Whole sentences/lines as units, with word splitting only for unusually long
  units.
- Page-by-page chunks for routines, calendars, and past papers.
- Whole table rows for table content.

The chunk includes a document title/category header. The first and last page
numbers are stored in metadata.

## Embedding and retrieval

The embedding model is `BAAI/bge-small-en-v1.5`. Text is encoded with
normalization for cosine similarity. ChromaDB is configured with cosine space.

The retrieval pipeline is:

1. Embed the original question and a rewritten search query.
2. Query ChromaDB using access-filtered metadata.
3. Run BM25 sparse search over the same chunks.
4. Fuse dense and sparse rankings using reciprocal rank fusion.
5. Apply a final cross-encoder rerank with `BAAI/bge-reranker-base`.
6. Use character n-gram similarity as a secondary score.
7. Send the highest-ranked evidence to the grounded answer agent.

This is actual RAG because the answer is generated from retrieved document
chunks, not by sending only the question to the LLM. The answer agent also
checks evidence grounding and prints source links.

## Authorization status

The retrieval layer filters ChromaDB metadata for `student` and `teacher`
roles and for student department/semester profile. The access-control evaluation
creates a temporary teacher-only document and verifies authorized and
unauthorized outcomes.

The current FastAPI `/chat` endpoint requires a shared `BACKEND_KEY` for
teacher requests and profile-scoped requests. This is backend-to-frontend
protection, not real user authentication. It does not yet prove login,
identity, roles, or per-user authorization. Those features should be added
after the core RAG tests pass reliably.

## LLM integration

The default local LLM is `Qwen/Qwen2.5-7B-Instruct`. Gemini can be selected
through `LLM_BACKEND=gemini`. The LLM receives retrieved evidence and a
strict system instruction to answer only from that evidence. Unsupported
questions are rejected.

## Evaluation

Run the evaluation from `backend`:

```powershell
python -m eval.run_all --name local
```

The runner evaluates:

- **Document retrieval:** relevant source at rank 1/3/5/8 and MRR.
- **Answer correctness:** automatic checks for expected answer content.
- **Citation accuracy:** source links and evidence labels in the manual review
  file.
- **Role authorization:** authorized and unauthorized document outcomes.
- **Response time:** average seconds per answer test.
- **Insufficient information:** refusal behavior for unsupported questions.

The current evaluation output includes answer accuracy, authorization accuracy,
average response time, precision@5, recall@5, and MRR. Citation correctness
still requires manual review. Saved evidence is in
`backend/eval/results_gemini.json`; `backend/eval/summary.md` explains how to
interpret it.

## Core-first roadmap

1. Run and verify the RAG and access-control evaluation.
2. Resolve retrieval, citation, and refusal failures.
3. Add real user authentication and server-enforced RBAC.
4. Add a relational database for users, classes, and chat history.
5. Connect Streamlit's remaining prototype features to FastAPI.

Do not claim the complete application is finished until steps 3-5 are
demonstrated end to end.
