"""文档解析模块。"""

from __future__ import annotations

import logging
from pathlib import Path

SUPPORTED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx"}


def load_document_text(path: Path) -> str:
    """按扩展名解析文档文本。"""

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"不支持的文件类型：{suffix}")
    if suffix in {".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".pdf":
        return _load_pdf(path)
    if suffix == ".docx":
        return _load_docx(path)
    raise ValueError(f"不支持的文件类型：{suffix}")


def _load_pdf(path: Path) -> str:
    """用 pypdf 解析 PDF，并保留页码标记。"""

    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(str(path))
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        pages.append(f"\n\n[page {index}]\n{page.extract_text() or ''}")
    return "\n".join(pages).strip()


def _load_docx(path: Path) -> str:
    """解析 DOCX 段落。"""

    from docx import Document

    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs).strip()
