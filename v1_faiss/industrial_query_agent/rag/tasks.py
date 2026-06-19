"""Celery 文档处理任务。"""

from __future__ import annotations

from pathlib import Path

from celery import shared_task
from django.db import close_old_connections

from rag.processing import _process_document


@shared_task(name="rag.process_document")
def process_document_task(document_id: int, temp_path: str, filename: str, md5: str) -> int:
    """处理单个上传文档。

    task 只接收可序列化参数，不传 ORM 对象，避免跨进程或跨线程共享数据库连接。
    """

    close_old_connections()
    try:
        from query_app.models import Document, ProcessingJob

        document = Document.objects.get(id=document_id)
        job = document.jobs.order_by("-updated_at").first()
        if job is None:
            job = ProcessingJob.objects.create(document=document, stage="queued", progress=document.progress)
        _process_document(document, job, Path(temp_path), filename, md5)
        return document_id
    finally:
        close_old_connections()
