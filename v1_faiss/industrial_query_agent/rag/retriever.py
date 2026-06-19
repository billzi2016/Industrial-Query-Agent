"""FAISS 检索模块。"""

from pathlib import Path

from rag.config import load_config
from rag.embeddings import embed_texts
from rag.faiss_store import search_index


def retrieve_chunks(question: str, documents) -> list[dict]:
    from query_app.models import DocumentChunk

    cfg = load_config()
    top_k = int(cfg["retrieval"]["top_k"])
    budget = int(cfg["retrieval"]["max_context_tokens_from_chunks"])
    query_embedding = embed_texts([question])[0]
    candidates = []
    for document in documents:
        index_path = Path(document.processed_dir) / "faiss" / "index.faiss"
        if index_path.exists():
            candidates.extend(search_index(index_path, query_embedding, top_k))
    candidates.sort(key=lambda item: item[1], reverse=True)
    chunks = {c.id: c for c in DocumentChunk.objects.filter(id__in=[cid for cid, _ in candidates]).select_related("document")}
    selected, used = [], 0
    for chunk_id, score in candidates:
        chunk = chunks.get(chunk_id)
        if not chunk or used + chunk.token_count > budget:
            continue
        used += chunk.token_count
        selected.append({"chunk": chunk, "score": score, "document": chunk.document})
        if len(selected) >= top_k:
            break
    return selected
