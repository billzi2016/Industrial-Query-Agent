"""LLM 调用模块。"""

from rag.providers.factory import get_chat_provider


def chat(messages: list[dict], options: dict | None = None) -> str:
    return get_chat_provider().chat(messages, options)
