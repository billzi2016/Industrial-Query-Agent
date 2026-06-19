"""文档处理进度 payload。

Ninja JSON 进度接口和 SSE 事件流都使用同一份结构，避免前端看到的字段不一致。
"""

from __future__ import annotations


def build_progress_payload(document) -> dict:
    """把 Document + 最新 ProcessingJob 转成前端需要的技术进度信息。"""

    job = document.jobs.order_by("-updated_at").first()
    payload = {
        "document_id": document.id,
        "filename": document.original_filename,
        "status": document.status,
        "md5": document.md5,
        "file_type": document.file_type,
        "token_count": document.token_count,
        "chunk_count": document.chunk_count,
        "processed_dir": document.processed_dir,
        "stage": document.status,
        "progress": document.progress,
        "current_count": 0,
        "total_count": document.chunk_count,
        "error_message": document.error_message,
    }
    if job:
        payload.update(
            {
                "stage": job.stage,
                "progress": job.progress,
                "current_count": job.current_count,
                "total_count": job.total_count or document.chunk_count,
                "error_message": job.error_message or document.error_message,
            }
        )
    return payload
