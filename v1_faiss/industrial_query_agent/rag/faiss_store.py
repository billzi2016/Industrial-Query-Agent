"""FAISS index 保存与查询模块。"""

import json
from pathlib import Path

import faiss
import numpy as np


def build_and_save_index(path: Path, embeddings: list[list[float]], chunk_ids: list[int]) -> None:
    """构建 cosine FAISS 索引并保存 chunk ID 映射。"""

    path.parent.mkdir(parents=True, exist_ok=True)
    matrix = np.asarray(embeddings, dtype="float32")
    if matrix.ndim != 2 or matrix.shape[0] == 0:
        raise ValueError("embedding 为空，无法构建 FAISS 索引")
    faiss.normalize_L2(matrix)
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix)
    faiss.write_index(index, str(path))
    path.with_suffix(".mapping.json").write_text(json.dumps({"chunk_ids": chunk_ids}, ensure_ascii=False, indent=2), encoding="utf-8")


def search_index(path: Path, query_embedding: list[float], top_k: int) -> list[tuple[int, float]]:
    """查询 FAISS index，返回 `(chunk_id, score)`。"""

    index = faiss.read_index(str(path))
    chunk_ids = json.loads(path.with_suffix(".mapping.json").read_text(encoding="utf-8"))["chunk_ids"]
    query = np.asarray([query_embedding], dtype="float32")
    faiss.normalize_L2(query)
    scores, positions = index.search(query, top_k)
    return [(int(chunk_ids[pos]), float(score)) for pos, score in zip(positions[0], scores[0], strict=False) if pos >= 0]
