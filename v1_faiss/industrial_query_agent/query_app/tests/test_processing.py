"""文档处理测试。"""

import shutil
from pathlib import Path
from unittest.mock import patch

import h5py
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase

from query_app.models import Document
from query_app.tests.helpers import fake_embed_texts
from rag.processing import build_document_slug, document_artifacts_ready

PROJECT_DIR = Path(__file__).resolve().parents[2]


class V1ProcessingTests(TestCase):
    def setUp(self): self.client = Client()
    def tearDown(self): shutil.rmtree(PROJECT_DIR / "documents", ignore_errors=True)

    def test_document_slug_uses_filename_and_md5_prefix(self):
        self.assertEqual(build_document_slug("QSFP-DD Hardware Spec Rev 6.3.pdf", "abcdef1234567890"), "qsfp_dd_hardware_spec_rev_6_3_abcdef12")

    @patch("rag.processing.embed_texts", side_effect=fake_embed_texts)
    def test_markdown_upload_builds_hdf5_and_faiss(self, _mock_embed):
        uploaded = SimpleUploadedFile("qsfp_compliance.md", b"# QSFP-DD import note\n\nQSFP-DD optical modules may require export control review.", content_type="text/markdown")
        response = self.client.post("/api/documents/upload", {"file": uploaded})
        self.assertEqual(response.status_code, 200, response.content)
        document = Document.objects.get(id=response.json()["id"])
        processed_dir = Path(document.processed_dir)
        self.assertTrue(document_artifacts_ready(document))
        self.assertIn("qsfp_compliance_", processed_dir.name)
        self.assertNotEqual(processed_dir.name, str(document.id))
        with h5py.File(processed_dir / "embeddings" / "embeddings.h5", "r") as h5:
            dataset = h5["embeddings"]
            self.assertEqual(dataset.compression, "gzip")
            self.assertEqual(dataset.compression_opts, 1)
