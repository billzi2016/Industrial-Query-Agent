"""provider 抽象定义。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class ProviderHealth:
    ok: bool
    status: str
    details: dict


class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def health_check(self) -> ProviderHealth: ...


class ChatProvider(Protocol):
    def chat(self, messages: list[dict], options: dict | None = None) -> str: ...
    def health_check(self) -> ProviderHealth: ...
