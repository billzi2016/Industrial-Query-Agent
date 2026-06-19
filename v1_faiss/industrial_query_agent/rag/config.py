"""配置读取模块。"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def load_config() -> dict[str, Any]:
    """加载 `config.yaml` 和 `.env`。"""

    load_dotenv(PROJECT_DIR / ".env")
    with (PROJECT_DIR / "config.yaml").open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def storage_path(config_key: str) -> Path:
    """返回 storage 配置对应的绝对路径。"""

    return PROJECT_DIR / load_config()["storage"][config_key]


def get_env(name: str) -> str | None:
    """读取环境变量。"""

    return os.environ.get(name)
