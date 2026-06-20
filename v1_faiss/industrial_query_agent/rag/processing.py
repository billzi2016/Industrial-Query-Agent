"""文档处理流水线。"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone

from rag.chunker import chunk_text
from rag.config import load_config, storage_path
from rag.embeddings import embed_texts
from rag.faiss_store import build_and_save_index
from rag.hdf5_store import save_embeddings
from rag.loaders import SUPPORTED_EXTENSIONS, load_document_text
from rag.tokenizer import count_tokens


def calculate_md5(path: Path) -> str:
    """按块计算 MD5；这里只用于去重，不用于安全用途。"""

    digest = hashlib.md5()  # noqa: S324
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_document_slug(filename: str, md5: str, max_stem_length: int = 80) -> str:
    """生成 `安全文件名_md5前8位` 的可读处理目录名。"""

    stem = Path(filename).stem.lower()
    safe_stem = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")[:max_stem_length].strip("_") or "document"
    return f"{safe_stem}_{md5[:8]}"


def document_artifacts_ready(document) -> bool:
    """确认 ready 文档的 text/chunks/HDF5/FAISS 文件仍存在。"""

    if document.status != "ready" or not document.processed_dir or not document.extracted_text_path:
        return False
    base = Path(document.processed_dir)
    required = [Path(document.extracted_text_path), base / "chunks" / "chunks.jsonl", base / "embeddings" / "embeddings.h5", base / "faiss" / "index.faiss"]
    return all(path.exists() for path in required)


def save_uploaded_file(uploaded_file: UploadedFile) -> Path:
    """保存上传文件到 raw/uploads。"""

    uploads_dir = storage_path("raw_dir") / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    target = uploads_dir / uploaded_file.name
    with target.open("wb") as fh:
        for chunk in uploaded_file.chunks():
            fh.write(chunk)
    return target


def process_upload(uploaded_file: UploadedFile):
    """处理上传文件；同 MD5 且产物完整则复用。"""

    from query_app.models import Document, DocumentChunk, ProcessingJob

    temp_path = save_uploaded_file(uploaded_file)
    suffix = temp_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        temp_path.unlink(missing_ok=True)
        raise ValueError(f"不支持的文件类型：{suffix}")
    md5 = calculate_md5(temp_path)
    for existing in Document.objects.filter(md5=md5, status="ready").order_by("-created_at"):
        if document_artifacts_ready(existing):
            temp_path.unlink(missing_ok=True)
            return existing
        existing.status = "failed"
        existing.error_message = "文档记录为 ready，但落盘处理文件缺失，请重新上传。"
        existing.save(update_fields=["status", "error_message", "updated_at"])

    document = Document.objects.create(original_filename=uploaded_file.name, file_path=str(temp_path), md5=md5, file_type=suffix, source_category="uploads", status="uploaded")
    job = ProcessingJob.objects.create(document=document, stage="uploaded", progress=0)
    return _process_document(document, job, temp_path, uploaded_file.name, md5)


def enqueue_upload(uploaded_file: UploadedFile):
    """保存上传文件并提交 Celery 任务，立即返回 Document。

    测试 eager 模式下 task 会同步执行；开发默认由 Celery worker 异步执行。
    前端拿到 document_id 后通过 SSE 或 polling 展示阶段和百分比。
    """

    from query_app.models import Document, ProcessingJob
    from rag.tasks import process_document_task

    temp_path = save_uploaded_file(uploaded_file)
    suffix = temp_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        temp_path.unlink(missing_ok=True)
        raise ValueError(f"不支持的文件类型：{suffix}")
    md5 = calculate_md5(temp_path)
    for existing in Document.objects.filter(md5=md5).exclude(status__in=["failed"]).order_by("-created_at"):
        if existing.status == "ready":
            if document_artifacts_ready(existing):
                temp_path.unlink(missing_ok=True)
                return existing
            existing.status = "failed"
            existing.error_message = "文档记录为 ready，但落盘处理文件缺失，请重新上传。"
            existing.save(update_fields=["status", "error_message", "updated_at"])
            continue
        temp_path.unlink(missing_ok=True)
        return existing
    for existing in Document.objects.filter(md5=md5, status="ready").order_by("-created_at"):
        if document_artifacts_ready(existing):
            temp_path.unlink(missing_ok=True)
            return existing
        existing.status = "failed"
        existing.error_message = "文档记录为 ready，但落盘处理文件缺失，请重新上传。"
        existing.save(update_fields=["status", "error_message", "updated_at"])

    document = Document.objects.create(
        original_filename=uploaded_file.name,
        file_path=str(temp_path),
        md5=md5,
        file_type=suffix,
        source_category="uploads",
        status="queued",
        progress=1,
    )
    ProcessingJob.objects.create(document=document, stage="queued", progress=1)
    process_document_task.delay(document.id, str(temp_path), uploaded_file.name, md5)
    if settings.CELERY_TASK_ALWAYS_EAGER:
        document.refresh_from_db()
    return document


def _process_document(document, job, temp_path: Path, filename: str, md5: str):
    """执行真正的文档处理流水线。"""

    from query_app.models import DocumentChunk

    try:
        processed_dir = storage_path("processed_dir") / build_document_slug(filename, md5)
        original_dir, text_dir, chunks_dir, metadata_dir = (processed_dir / "original", processed_dir / "text", processed_dir / "chunks", processed_dir / "metadata")
        for directory in (original_dir, text_dir, chunks_dir, metadata_dir):
            directory.mkdir(parents=True, exist_ok=True)
        source_path = original_dir / filename
        shutil.move(str(temp_path), source_path)
        _update_progress(document, job, "extracting_text", 15)
        text = load_document_text(source_path)
        extracted_text_path = text_dir / "extracted.txt"
        extracted_text_path.write_text(text, encoding="utf-8")
        _update_progress(document, job, "counting_tokens", 30)
        token_count = count_tokens(text)
        _update_progress(document, job, "chunking", 40)
        chunks = chunk_text(text)
        document.token_count = token_count
        document.chunk_count = len(chunks)
        document.save(update_fields=["token_count", "chunk_count", "updated_at"])
        with (chunks_dir / "chunks.jsonl").open("w", encoding="utf-8") as fh:
            for chunk in chunks:
                fh.write(json.dumps(chunk.__dict__, ensure_ascii=False) + "\n")
        _update_progress(document, job, "embedding", 55, total=len(chunks))
        embeddings, chunk_ids = [], []
        embedding_batch_size = int(load_config()["providers"]["embedding"].get("batch_size", 64))
        for batch_start in range(0, len(chunks), embedding_batch_size):
            batch = chunks[batch_start : batch_start + embedding_batch_size]
            batch_embeddings = embed_texts([chunk.text for chunk in batch])
            if len(batch_embeddings) != len(batch):
                raise ValueError(f"Embedding provider 返回数量不匹配：期望 {len(batch)}，实际 {len(batch_embeddings)}")
            for chunk, embedding in zip(batch, batch_embeddings, strict=True):
                db_chunk = DocumentChunk.objects.create(document=document, chunk_index=chunk.chunk_index, text=chunk.text, token_start=chunk.token_start, token_end=chunk.token_end, token_count=chunk.token_count, metadata={"source_file": filename})
                embeddings.append(embedding)
                chunk_ids.append(db_chunk.id)
            processed_count = min(batch_start + len(batch), len(chunks))
            job.current_count, job.total_count, job.progress = processed_count, len(chunks), 55 + int(processed_count / max(1, len(chunks)) * 25)
            job.save(update_fields=["current_count", "total_count", "progress", "updated_at"])
            document.status = "embedding"
            document.progress = job.progress
            document.save(update_fields=["status", "progress", "updated_at"])
        _update_progress(document, job, "building_faiss", 85)
        save_embeddings(processed_dir / "embeddings" / "embeddings.h5", embeddings, chunk_ids)
        build_and_save_index(processed_dir / "faiss" / "index.faiss", embeddings, chunk_ids)
        _update_progress(document, job, "saving", 95)
        document.file_path, document.processed_dir, document.extracted_text_path = str(source_path), str(processed_dir), str(extracted_text_path)
        document.token_count, document.chunk_count, document.status, document.progress = token_count, len(chunks), "ready", 100
        document.save()
        (metadata_dir / "document.json").write_text(json.dumps({"document_id": document.id, "original_filename": document.original_filename, "md5": document.md5, "token_count": token_count, "chunk_count": len(chunks)}, ensure_ascii=False, indent=2), encoding="utf-8")
        job.stage, job.progress, job.finished_at = "ready", 100, timezone.now()
        job.save(update_fields=["stage", "progress", "finished_at", "updated_at"])
        return document
    except Exception as exc:
        document.status, document.error_message = "failed", str(exc)
        document.save(update_fields=["status", "error_message", "updated_at"])
        job.stage, job.error_message, job.finished_at = "failed", str(exc), timezone.now()
        job.save(update_fields=["stage", "error_message", "finished_at", "updated_at"])
        raise


def _update_progress(document, job, stage: str, progress: int, total: int = 0) -> None:
    document.status, document.progress = stage, progress
    document.save(update_fields=["status", "progress", "updated_at"])
    job.stage, job.progress, job.total_count = stage, progress, total
    job.save(update_fields=["stage", "progress", "total_count", "updated_at"])
