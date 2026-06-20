"""Celery 应用入口。

默认使用 eager 模式，任务会在当前 Django 进程内立即执行，方便本地 demo 和测试。
如果把 `config.yaml` 的 `queue.mode` 改为 `redis`，再启动独立 worker 即可切换为
真正异步的后台任务。
"""

from __future__ import annotations

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "industrial_query_agent.settings")

app = Celery("industrial_query_agent")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(["rag"])
