# Industrial Query Agent v1 FAISS

Industrial Query Agent v1 is a local-first industrial document RAG system built with Django, Django Ninja, Ollama, Celery, SSE, FAISS, and HDF5.

This version is the FAISS-based implementation. It supports drag-and-drop document upload, token-aware chunking, Ollama embeddings, HDF5 embedding persistence, FAISS indexing, and multi-turn chat over uploaded documents.

## Layout

- Product requirements: `PRD.md`
- Chinese README: `README_CN.md`
- Django project: `industrial_query_agent/`
- Django entrypoint: `industrial_query_agent/manage.py`
- API layer: Django Ninja
- Background processing: Celery
- Progress transport: Server-Sent Events with polling fallback
- Vector retrieval: FAISS
- Embedding cache: HDF5 via `h5py`

Runtime document data is stored under:

```text
industrial_query_agent/documents/
```

That directory is ignored by Git because uploaded industrial documents and generated indexes may be large or sensitive.

## Quick Start

```bash
cd v1_faiss/industrial_query_agent
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/`.

By default Celery runs in eager mode, so Redis and a separate worker are not required for local demos.

Recommended development startup:

```bash
cd v1_faiss/industrial_query_agent
bash scripts/dev.sh
```

If port `8000` is already in use:

```bash
bash scripts/dev.sh 127.0.0.1:8001
```

## Optional Redis Worker

For real asynchronous processing, change `config.yaml`:

```yaml
queue:
  provider: celery
  mode: redis
```

Then run Django and Celery separately:

```bash
python manage.py runserver
celery -A industrial_query_agent worker -l info
```

Redis is optional for v1. SQLite remains the default database.

## Models

The default configuration uses Ollama:

- Embedding: `qwen3-embedding:8b`
- Chat: `gpt-oss:120b`

Chat can be switched to OpenRouter in `config.yaml`. OpenRouter credentials must be provided through `.env`, not committed to source control.

Example:

```bash
cp .env.example .env
```

Then set:

```text
OPENROUTER_API_KEY=...
```

## Supported Files

- PDF
- TXT
- Markdown
- DOCX

PDF parsing requires `pypdf`, which is included in `requirements.txt`.

## UI

- The left document panel is resizable by dragging its divider.
- The right evidence panel is resizable by dragging its divider.
- Failed document records show a delete button in the document list.
- Upload progress is streamed with SSE and falls back to HTTP polling if the stream disconnects.
- The progress message exposes stage, percentage, MD5, file type, token count, chunk count, current chunk, processed directory, Celery, HDF5, and FAISS details.

## Processing Layout

Processed documents are stored using a readable slug:

```text
documents/processed/<safe_filename>_<md5_prefix>/
  original/
  text/
  chunks/
  embeddings/
  faiss/
  metadata/
```

Example:

```text
documents/processed/arxiv_qsfp_fpga_1103_0128_d0b4463e/
```

This avoids unreadable directories like `documents/processed/2/` and prevents collisions for files with the same name but different content.

## Tests

Run the Django tests:

```bash
cd v1_faiss/industrial_query_agent
python manage.py test query_app
```

Tests live in:

```text
query_app/tests/
  test_api.py
  test_processing.py
```

The tests mock model calls, so they do not require Ollama or OpenRouter.
Celery runs in eager mode during tests, so tests do not require Redis.

## Test Documents

Repository-level sample documents can be placed in:

```text
test_docs/
```

This directory is ignored by Git. Current examples include NIST OT security, EAR Part 744 Markdown, and public QSFP/OSFP-related PDFs.

## Stale Runtime Data

If a document appears as `ready` in the UI but its generated files were deleted, the app now detects the missing artifacts and marks the document as `failed`.

Re-upload the file to regenerate:

- extracted text
- chunks
- HDF5 embeddings
- FAISS index

Failed records can be removed from the UI with the delete button.
