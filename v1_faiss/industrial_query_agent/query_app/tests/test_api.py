"""API 测试。"""

import shutil
from pathlib import Path
from unittest.mock import patch

from django.db.utils import OperationalError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase

from query_app.models import Document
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

    @patch("rag.processing.embed_texts", side_effect=fake_embed_texts)
    @patch("rag.retriever.embed_texts", side_effect=fake_embed_texts)
    @patch("rag.llm.chat", return_value="QSFP-DD 合规回答")
    def test_chat_api_returns_answer_and_citations(self, _mock_chat, _mock_retriever_embed, _mock_processing_embed):
        uploaded = SimpleUploadedFile("ear_qsfp.md", b"QSFP-DD module compliance note.", content_type="text/markdown")
        document_id = process_upload(uploaded).id
        response = self.client.post("/api/chat", data={"question": "QSFP-DD?", "document_ids": [document_id]}, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["citations"][0]["document_id"], document_id)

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

    @patch("rag.processing.embed_texts", side_effect=fake_embed_texts)
    def test_document_events_stream_progress_payload(self, _mock_processing_embed):
        """SSE 应推送和 JSON progress 一致的技术进度 payload。"""

        uploaded = SimpleUploadedFile("sse_qsfp.md", b"QSFP-DD module compliance note.", content_type="text/markdown")
        document_id = self.client.post("/api/documents/upload", {"file": uploaded}).json()["id"]
        response = self.client.get(f"/api/documents/{document_id}/events")
        first_event = next(response.streaming_content).decode("utf-8")
        self.assertIn("event: progress", first_event)
        self.assertIn('"stage": "ready"', first_event)
