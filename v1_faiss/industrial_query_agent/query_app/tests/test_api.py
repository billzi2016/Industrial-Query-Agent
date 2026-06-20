"""API 测试。"""

import shutil
from pathlib import Path
from unittest.mock import patch

from django.db.utils import OperationalError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

from query_app.models import ChatMessage, Conversation, Document
from query_app.tests.helpers import fake_embed_texts
from rag.processing import process_upload

PROJECT_DIR = Path(__file__).resolve().parents[2]


class V1ApiTests(TestCase):
    def setUp(self): self.client = Client()
    def tearDown(self): shutil.rmtree(PROJECT_DIR / "documents", ignore_errors=True)

    def test_provider_health_api_uses_compact_payload(self):
        payload = {"ok": True, "embedding": {"ok": True, "status": "ready", "details": {"provider": "ollama", "model": "qwen3-embedding:8b", "model_count": 3}}, "chat": {"ok": True, "status": "ready", "details": {"provider": "ollama", "model": "gpt-oss:120b", "model_count": 3}}}
        with patch("query_app.api.check_providers", return_value=payload):
            data = self.client.get("/api/health/providers").json()
        self.assertNotIn("models", data["embedding"]["details"])

    def test_database_not_initialized_error_is_readable(self):
        """缺表错误应返回清晰 JSON，而不是 traceback。"""

        with patch("query_app.api.Document.objects.order_by", side_effect=OperationalError("no such table: query_app_document")):
            response = self.client.get("/api/documents")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"], "database_not_initialized")

    def test_delete_failed_document_record_does_not_delete_project(self):
        document = Document.objects.create(original_filename="bad.pdf", file_path="", md5="0"*32, file_type=".pdf", status="failed")
        response = self.client.delete(f"/api/documents/{document.id}")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue((PROJECT_DIR / "manage.py").exists())
        self.assertFalse(Document.objects.filter(id=document.id).exists())

    def test_delete_ready_document_removes_safe_artifacts(self):
        """任意状态文档都可删除，但只能清理 documents/ 下的安全产物。"""

        processed_dir = PROJECT_DIR / "documents" / "processed" / "delete_me"
        original_dir = processed_dir / "original"
        original_dir.mkdir(parents=True, exist_ok=True)
        raw_file = original_dir / "delete_me.md"
        raw_file.write_text("QSFP-DD", encoding="utf-8")
        document = Document.objects.create(
            original_filename="delete_me.md",
            file_path=str(raw_file),
            processed_dir=str(processed_dir),
            md5="2" * 32,
            file_type=".md",
            status="ready",
        )

        response = self.client.delete(f"/api/documents/{document.id}")

        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Document.objects.filter(id=document.id).exists())
        self.assertFalse(processed_dir.exists())
        self.assertTrue((PROJECT_DIR / "manage.py").exists())

    @patch("rag.processing.embed_texts", side_effect=fake_embed_texts)
    @patch("rag.retriever.embed_texts", side_effect=fake_embed_texts)
    @patch("rag.llm.chat", side_effect=["QSFP-DD 合规回答", "QSFP-DD 合规摘要"])
    def test_chat_api_returns_answer_and_citations(self, _mock_chat, _mock_retriever_embed, _mock_processing_embed):
        uploaded = SimpleUploadedFile("ear_qsfp.md", b"QSFP-DD module compliance note.", content_type="text/markdown")
        document_id = process_upload(uploaded).id
        response = self.client.post("/api/chat", data={"question": "QSFP-DD?", "document_ids": [document_id]}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["citations"][0]["document_id"], document_id)
        self.assertEqual(Conversation.objects.get(id=response.json()["conversation_id"]).summary, "QSFP-DD 合规摘要")

    @patch("rag.processing.embed_texts", side_effect=fake_embed_texts)
    def test_upload_api_returns_document_for_progress_polling(self, _mock_processing_embed):
        """上传 API 应返回文档记录，进度接口暴露完整技术字段。"""

        uploaded = SimpleUploadedFile("queued_qsfp.md", b"QSFP-DD module compliance note.", content_type="text/markdown")
        response = self.client.post("/api/documents/upload", {"file": uploaded})
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["status"], "ready")
        progress = self.client.get(f"/api/documents/{data['id']}/progress")
        self.assertEqual(progress.status_code, 200, progress.content)
        progress_data = progress.json()
        self.assertEqual(progress_data["document_id"], data["id"])
        self.assertEqual(progress_data["filename"], "queued_qsfp.md")
        self.assertEqual(progress_data["stage"], "ready")
        self.assertEqual(progress_data["file_type"], ".md")
        self.assertIn("token_count", progress_data)
        self.assertIn("chunk_count", progress_data)

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("rag.tasks.process_document_task.delay")
    def test_upload_api_queues_task_without_blocking_request(self, mock_delay):
        """非 eager 模式下上传应立即返回 queued，由 worker 后台处理。"""

        uploaded = SimpleUploadedFile("async_qsfp.md", b"QSFP-DD module compliance note.", content_type="text/markdown")
        response = self.client.post("/api/documents/upload", {"file": uploaded})
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data["status"], "queued")
        self.assertEqual(data["progress"], 1)
        mock_delay.assert_called_once()

    @override_settings(CELERY_TASK_ALWAYS_EAGER=False)
    @patch("rag.tasks.process_document_task.delay")
    def test_upload_reuses_existing_processing_document_by_md5(self, mock_delay):
        """重复上传同一文件时应复用未完成记录，避免 UI 和后台出现重复任务。"""

        first = SimpleUploadedFile("same_qsfp.md", b"same QSFP-DD content", content_type="text/markdown")
        second = SimpleUploadedFile("same_qsfp.md", b"same QSFP-DD content", content_type="text/markdown")

        first_data = self.client.post("/api/documents/upload", {"file": first}).json()
        second_data = self.client.post("/api/documents/upload", {"file": second}).json()

        self.assertEqual(second_data["id"], first_data["id"])
        self.assertEqual(Document.objects.filter(md5=first_data["md5"]).count(), 1)
        mock_delay.assert_called_once()

    def test_conversation_history_can_pin_load_and_delete(self):
        """History 应支持列表、置顶、加载消息和删除。"""

        conversation = Conversation.objects.create(title="QSFP-DD 法规")
        ChatMessage.objects.create(conversation=conversation, role="user", content="QSFP-DD 要遵守什么？")
        ChatMessage.objects.create(
            conversation=conversation,
            role="assistant",
            content="需要看 EAR 和进口合规。",
            citations=[{"document_id": 1, "filename": "ear.md", "mode": "direct_context"}],
        )

        listed = self.client.get("/api/conversations")
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual(listed.json()[0]["last_question"], "QSFP-DD 要遵守什么？")

        pinned = self.client.post(f"/api/conversations/{conversation.id}/pin", data={"is_pinned": True}, content_type="application/json")
        self.assertEqual(pinned.status_code, 200, pinned.content)
        self.assertTrue(pinned.json()["is_pinned"])

        detail = self.client.get(f"/api/conversations/{conversation.id}")
        self.assertEqual(detail.status_code, 200, detail.content)
        self.assertEqual(len(detail.json()["messages"]), 2)
        self.assertEqual(detail.json()["messages"][1]["citations"][0]["mode"], "direct_context")

        deleted = self.client.delete(f"/api/conversations/{conversation.id}")
        self.assertEqual(deleted.status_code, 200, deleted.content)
        self.assertFalse(Conversation.objects.filter(id=conversation.id).exists())

    @patch("rag.processing.embed_texts", side_effect=fake_embed_texts)
    def test_document_events_stream_progress_payload(self, _mock_processing_embed):
        """SSE 应推送和 JSON progress 一致的技术进度 payload。"""

        uploaded = SimpleUploadedFile("sse_qsfp.md", b"QSFP-DD module compliance note.", content_type="text/markdown")
        document_id = self.client.post("/api/documents/upload", {"file": uploaded}).json()["id"]
        response = self.client.get(f"/api/documents/{document_id}/events")
        first_event = next(response.streaming_content).decode("utf-8")
        self.assertIn("event: progress", first_event)
        self.assertIn('"stage": "ready"', first_event)

    def test_document_events_stream_intermediate_processing_payload(self):
        """SSE 对未完成任务应先推送中间进度，而不是只覆盖 ready 终态。"""

        document = Document.objects.create(original_filename="long.pdf", file_path="/tmp/long.pdf", md5="1" * 32, file_type=".pdf", status="embedding", progress=62)
        document.jobs.create(stage="embedding", progress=62, current_count=3, total_count=10)
        response = self.client.get(f"/api/documents/{document.id}/events")
        first_event = next(response.streaming_content).decode("utf-8")
        self.assertIn('"stage": "embedding"', first_event)
        self.assertIn('"current_count": 3', first_event)
