# Industrial Query Agent

Local-first RAG workspace for industrial documents, compliance references, standards, datasheets, and manuals.

![Industrial Query Agent Web UI](v1_faiss/WebUI.png)

## Versions

- `v1_faiss/`: working Django implementation using FAISS, HDF5, Celery, SSE, SQLite, Ollama/OpenRouter providers.
- `v2_pgvector/`: PRD and scaffold for the PostgreSQL + pgvector version.

## v1 Quick Start

Terminal 1:

```bash
cd v1_faiss/industrial_query_agent
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Terminal 2:

```bash
cd v1_faiss/industrial_query_agent
celery -A industrial_query_agent worker -l info
```

Open `http://127.0.0.1:8000/`.

## Default Models

- Embedding: `qwen3-embedding:8b`
- Chat: `gpt-oss:120b`
- Embedding batch size: `64`

The provider layer can switch chat to OpenRouter through `config.yaml` and `.env`.

## Runtime Data

Uploaded and generated files are ignored by Git:

- `v1_faiss/industrial_query_agent/documents/`
- `v1_faiss/industrial_query_agent/runtime/`
- `test_docs/`

## Tests

```bash
cd v1_faiss/industrial_query_agent
python manage.py test query_app
```
