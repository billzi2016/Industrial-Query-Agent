"""provider 工厂。"""

from rag.config import load_config
from rag.providers.ollama import OllamaChatProvider, OllamaEmbeddingProvider
from rag.providers.openrouter import OpenRouterChatProvider


def get_embedding_provider():
    cfg = load_config()["providers"]["embedding"]
    params = cfg["ollama"]
    return OllamaEmbeddingProvider(params["base_url"], params["model"], int(params["timeout_seconds"]))


def get_chat_provider():
    cfg = load_config()["providers"]["chat"]
    active = cfg["active"]
    if active == "ollama":
        p = cfg["ollama"]
        return OllamaChatProvider(p["base_url"], p["model"], int(p["timeout_seconds"]))
    if active == "openrouter":
        p = cfg["openrouter"]
        return OpenRouterChatProvider(p["base_url"], p["api_key_env"], p["model"], int(p["timeout_seconds"]), p.get("site_url_env"), p.get("app_name_env"))
    raise ValueError(f"不支持的 chat provider：{active}")
