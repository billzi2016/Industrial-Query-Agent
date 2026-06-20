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

By default v1 uses Celery with a local filesystem broker. Redis is not required, but the worker must run in a second terminal for long PDFs to process asynchronously and stream visible progress.

Terminal 1:

```bash
cd v1_faiss/industrial_query_agent
python manage.py migrate
python manage.py runserver
```

Terminal 2:

```bash
cd v1_faiss/industrial_query_agent
celery -A industrial_query_agent worker -l info
```

Single-process development startup:

```bash
cd v1_faiss/industrial_query_agent
bash scripts/dev.sh
```

This starts Django only. In the default filesystem queue mode, start the Celery worker separately when you want document processing to run.

If port `8000` is already in use:

```bash
bash scripts/dev.sh 127.0.0.1:8001
```

To find and stop the process occupying port `8000` on macOS/Linux:

```bash
lsof -i :8000
kill <PID>
```

If the process does not exit:

```bash
kill -9 <PID>
```

## Queue Modes

The default queue mode is:

```yaml
queue:
  provider: celery
  mode: filesystem
```

This keeps SQLite and avoids mandatory Redis while still using a real Celery worker.

Celery port note:

- The Celery worker does not expose an HTTP port by default.
- In the default `filesystem` mode, Celery uses local queue files under `runtime/celery_queue/`.
- The queue directory is intentionally outside `documents/` so document cleanup cannot remove a running worker's broker files.
- Redis is only used if `queue.mode` is changed to `redis`; Redis normally listens on port `6379`.

For Redis, change `config.yaml`:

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

For tests, Django forces Celery eager mode automatically. Redis is optional for v1. SQLite remains the default database.

## Models

The default configuration uses Ollama:

- Embedding: `qwen3-embedding:8b`
- Chat: `gpt-oss:120b`
- Embedding batch size: `64`

Chat can be switched to OpenRouter in `config.yaml`. OpenRouter credentials must be provided through `.env`, not committed to source control.
Embedding requests are batched during document processing. Adjust `providers.embedding.batch_size` if the local model server needs smaller or larger batches.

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

![Industrial Query Agent Web UI](WebUI.png)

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
Celery runs in eager mode during tests, so tests do not require Redis or a worker.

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
