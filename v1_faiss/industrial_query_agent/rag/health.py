"""provider 健康检查。"""

from rag.providers.factory import get_chat_provider, get_embedding_provider


def check_providers() -> dict:
    embedding = get_embedding_provider().health_check()
    chat = get_chat_provider().health_check()
    return {"ok": embedding.ok and chat.ok, "embedding": embedding.__dict__, "chat": chat.__dict__}
