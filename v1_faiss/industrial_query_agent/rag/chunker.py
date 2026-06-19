"""token-aware 切块模块。"""

from __future__ import annotations

from dataclasses import dataclass

from rag.config import load_config
from rag.tokenizer import decode_tokens, encode_text


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    text: str
    token_start: int
    token_end: int
    token_count: int


def chunk_text(text: str) -> list[TextChunk]:
    """按 token size 和 overlap 切块。"""

    cfg = load_config()["chunking"]
    chunk_size = int(cfg["chunk_size_tokens"])
    overlap = int(cfg["chunk_overlap_tokens"])
    if overlap >= chunk_size:
        raise ValueError("chunk_overlap_tokens 必须小于 chunk_size_tokens")
    tokens = encode_text(text)
    chunks = []
    start = 0
    idx = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        part = tokens[start:end]
        chunks.append(TextChunk(idx, decode_tokens(part), start, end, len(part)))
        if end == len(tokens):
            break
        start = end - overlap
        idx += 1
    return chunks
