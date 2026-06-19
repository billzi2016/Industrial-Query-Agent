"""token 统计模块，统一使用 cl100k_base。"""

from __future__ import annotations

import tiktoken

from rag.config import load_config


def get_encoding():
    return tiktoken.get_encoding(load_config()["tokenizer"]["name"])


def count_tokens(text: str) -> int:
    return len(get_encoding().encode(text or ""))


def encode_text(text: str) -> list[int]:
    return get_encoding().encode(text or "")


def decode_tokens(tokens: list[int]) -> str:
    return get_encoding().decode(tokens)
