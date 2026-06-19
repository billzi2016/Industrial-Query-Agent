"""Ollama provider。"""

from __future__ import annotations

import requests

from rag.providers.base import ProviderHealth


class OllamaEmbeddingProvider:
    def __init__(self, base_url: str, model: str, timeout_seconds: int) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def embed(self, texts: list[str]) -> list[list[float]]:
        embeddings = []
        for text in texts:
            response = requests.post(f"{self.base_url}/api/embeddings", json={"model": self.model, "prompt": text}, timeout=self.timeout_seconds)
            response.raise_for_status()
            embeddings.append(response.json()["embedding"])
        return embeddings

    def health_check(self) -> ProviderHealth:
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            response.raise_for_status()
            models = [m["name"] for m in response.json().get("models", [])]
            return ProviderHealth(self.model in models, "ready" if self.model in models else "model_missing", {"provider": "ollama", "model": self.model, "model_count": len(models)})
        except Exception as exc:
            return ProviderHealth(False, "unavailable", {"provider": "ollama", "error": str(exc)})


class OllamaChatProvider:
    def __init__(self, base_url: str, model: str, timeout_seconds: int) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    def chat(self, messages: list[dict], options: dict | None = None) -> str:
        response = requests.post(f"{self.base_url}/api/chat", json={"model": self.model, "messages": messages, "stream": False, "options": options or {}}, timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()["message"]["content"]

    def health_check(self) -> ProviderHealth:
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            response.raise_for_status()
            models = [m["name"] for m in response.json().get("models", [])]
            return ProviderHealth(self.model in models, "ready" if self.model in models else "model_missing", {"provider": "ollama", "model": self.model, "model_count": len(models)})
        except Exception as exc:
            return ProviderHealth(False, "unavailable", {"provider": "ollama", "error": str(exc)})
