"""Django Ninja API schema。"""

from __future__ import annotations

from typing import Any

from ninja import Schema


class DocumentOut(Schema):
    id: int
    original_filename: str
    md5: str
    file_type: str
    token_count: int
    chunk_count: int
    status: str
    progress: int
    error_message: str


class ProgressOut(Schema):
    document_id: int
    filename: str
    status: str
    md5: str
    file_type: str
    token_count: int
    chunk_count: int
    processed_dir: str
    stage: str
    progress: int
    current_count: int
    total_count: int
    error_message: str


class ChatIn(Schema):
    question: str
    conversation_id: int | None = None
    document_ids: list[int] | None = None


class ChatOut(Schema):
    conversation_id: int
    answer: str
    citations: list[dict[str, Any]]
    mode: str


class ConversationPinIn(Schema):
    is_pinned: bool


class MessageOut(Schema):
    role: str
    content: str
    citations: list[dict[str, Any]]
    created_at: str


class ConversationOut(Schema):
    id: int
    title: str
    is_pinned: bool
    updated_at: str
    last_question: str
    last_answer: str


class ConversationDetailOut(ConversationOut):
    messages: list[MessageOut]
