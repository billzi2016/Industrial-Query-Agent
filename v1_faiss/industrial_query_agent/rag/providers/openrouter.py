"""OpenRouter chat provider。"""

from __future__ import annotations

import requests

from rag.config import get_env
from rag.providers.base import ProviderHealth


class OpenRouterChatProvider:
    def __init__(self, base_url: str, api_key_env: str, model: str, timeout_seconds: int, site_url_env: str | None = None, app_name_env: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.site_url_env = site_url_env
        self.app_name_env = app_name_env

    def _headers(self) -> dict[str, str]:
        key = get_env(self.api_key_env)
        if not key:
            raise RuntimeError(f"缺少环境变量：{self.api_key_env}")
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        if self.site_url_env and get_env(self.site_url_env):
            headers["HTTP-Referer"] = get_env(self.site_url_env) or ""
        if self.app_name_env and get_env(self.app_name_env):
            headers["X-Title"] = get_env(self.app_name_env) or ""
        return headers

    def chat(self, messages: list[dict], options: dict | None = None) -> str:
        payload = {"model": self.model, "messages": messages}
        if options:
            payload.update(options)
        response = requests.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=payload, timeout=self.timeout_seconds)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(bool(get_env(self.api_key_env)), "ready" if get_env(self.api_key_env) else "api_key_missing", {"provider": "openrouter", "model": self.model, "api_key_env": self.api_key_env})
