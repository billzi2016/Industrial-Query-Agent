"""Django Ninja API。"""

from __future__ import annotations

import shutil
from pathlib import Path

from django.db.utils import OperationalError
from django.http import JsonResponse
from ninja import File, NinjaAPI
from ninja.files import UploadedFile

from rag.config import load_config, storage_path
from rag.health import check_providers
from rag.processing import document_artifacts_ready, enqueue_upload
from rag.retriever import retrieve_chunks
from rag.tokenizer import count_tokens
from query_app.models import ChatMessage, Conversation, Document
from query_app.progress import build_progress_payload
from query_app.schemas import ChatIn, ChatOut, ConversationDetailOut, ConversationOut, ConversationPinIn, DocumentOut, ProgressOut

api = NinjaAPI(title="Industrial Query Agent v1 API")


@api.exception_handler(OperationalError)
def database_error_handler(request, exc):
    """把数据库未初始化错误转成可读 JSON。

    开发阶段最常见的问题是启动 runserver 前忘记执行 `migrate`，这时 SQLite
    会报 `no such table`。这里给前端一个明确动作，而不是返回大段 traceback。
    """

    message = str(exc)
    if "no such table" in message:
        return JsonResponse(
            {
                "ok": False,
                "error": "database_not_initialized",
                "message": "数据库未初始化，请先在 v1_faiss/industrial_query_agent 下执行：python manage.py migrate",
            },
            status=503,
        )
    return JsonResponse({"ok": False, "error": "database_error", "message": message}, status=500)


@api.get("/health/providers")
def provider_health(request):
    return check_providers()


@api.post("/documents/upload", response=DocumentOut)
def upload_document(request, file: UploadedFile = File(...)):
    return enqueue_upload(file)


@api.get("/documents", response=list[DocumentOut])
def list_documents(request):
    return list(Document.objects.order_by("-created_at"))


def _safe_remove_under_documents(path_value: str) -> None:
    """只允许删除 documents/ 下的子路径，防止空路径或 '.' 误删项目目录。"""

    if not path_value:
        return
    path = Path(path_value).resolve()
    documents_root = storage_path("documents_dir").resolve()
    if path in {documents_root, documents_root.parent}:
        return
    if documents_root not in path.parents:
        return
    if path.exists():
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)


@api.delete("/documents/{document_id}")
def delete_document(request, document_id: int):
    """删除文档记录和安全范围内的落盘文件。"""

    document = Document.objects.get(id=document_id)
    _safe_remove_under_documents(document.processed_dir)
    _safe_remove_under_documents(document.file_path)
    document.delete()
    return {"ok": True, "document_id": document_id}


@api.get("/documents/{document_id}/progress", response=ProgressOut)
def document_progress(request, document_id: int):
    document = Document.objects.get(id=document_id)
    return build_progress_payload(document)


@api.get("/conversations", response=list[ConversationOut])
def list_conversations(request):
    """返回历史对话，置顶优先，其次按更新时间倒序。"""

    conversations = Conversation.objects.order_by("-is_pinned", "-updated_at")[:50]
    return [_conversation_payload(conversation) for conversation in conversations]


@api.get("/conversations/{conversation_id}", response=ConversationDetailOut)
def get_conversation(request, conversation_id: int):
    conversation = Conversation.objects.get(id=conversation_id)
    payload = _conversation_payload(conversation)
    payload["messages"] = [
        {
            "role": message.role,
            "content": message.content,
            "citations": message.citations,
            "created_at": message.created_at.isoformat(),
        }
        for message in conversation.messages.order_by("created_at")
    ]
    return payload


@api.post("/conversations/{conversation_id}/pin", response=ConversationOut)
def pin_conversation(request, conversation_id: int, payload: ConversationPinIn):
    conversation = Conversation.objects.get(id=conversation_id)
    conversation.is_pinned = payload.is_pinned
    conversation.save(update_fields=["is_pinned", "updated_at"])
    return _conversation_payload(conversation)


@api.delete("/conversations/{conversation_id}")
def delete_conversation(request, conversation_id: int):
    Conversation.objects.get(id=conversation_id).delete()
    return {"ok": True, "conversation_id": conversation_id}


@api.post("/chat", response=ChatOut)
def chat(request, payload: ChatIn):
    from rag.conversation import maybe_compress_history
    from rag.llm import chat as call_llm

    conversation = Conversation.objects.get(id=payload.conversation_id) if payload.conversation_id else Conversation.objects.create(title=payload.question[:80])
    maybe_compress_history(conversation)
    documents = _select_documents(payload)
    if not documents:
        raise ValueError("没有可查询的 ready 文档，请先上传并处理文档。")
    direct_threshold = int(load_config()["context"]["direct_context_threshold_tokens"])
    citations = []
    if sum(d.token_count for d in documents) < direct_threshold:
        mode = "direct_context"
        evidence = _build_direct_evidence(documents, citations)
    else:
        mode = "rag"
        evidence = _build_rag_evidence(payload.question, documents, citations)
    answer = call_llm(_build_messages(conversation, payload.question, evidence))
    ChatMessage.objects.create(conversation=conversation, role="user", content=payload.question, token_count=count_tokens(payload.question))
    ChatMessage.objects.create(conversation=conversation, role="assistant", content=answer, token_count=count_tokens(answer), citations=citations)
    conversation.summary = _summarize_conversation_for_history(call_llm, payload.question, answer)
    conversation.save(update_fields=["summary", "updated_at"])
    return {"conversation_id": conversation.id, "answer": answer, "citations": citations, "mode": mode}


def _conversation_payload(conversation: Conversation) -> dict:
    messages = list(conversation.messages.order_by("-created_at")[:6])
    last_question = next((message.content for message in messages if message.role == "user"), "")
    last_answer = next((message.content for message in messages if message.role == "assistant"), "")
    return {
        "id": conversation.id,
        "title": conversation.title or last_question[:80] or f"Conversation {conversation.id}",
        "is_pinned": conversation.is_pinned,
        "updated_at": conversation.updated_at.isoformat(),
        "last_question": last_question,
        "last_answer": conversation.summary or last_answer,
    }


def _summarize_conversation_for_history(call_llm, question: str, answer: str) -> str:
    """用当前 LLM 为 History 生成一句话摘要；失败时不影响主回答。"""

    try:
        summary = call_llm(
            [
                {"role": "system", "content": "你是对话标题生成器。只输出一句简短中文摘要，不超过30个字，不要 Markdown，不要解释。"},
                {"role": "user", "content": f"用户问题：{question}\n\n助手回答：{answer[:2000]}"},
            ]
        ).strip()
    except Exception:
        return question[:80]
    return summary.replace("\n", " ")[:80] or question[:80]


def _select_documents(payload: ChatIn):
    queryset = Document.objects.filter(status="ready").order_by("-created_at")
    if payload.document_ids:
        queryset = queryset.filter(id__in=payload.document_ids)
    ready = []
    for document in queryset:
        if document_artifacts_ready(document):
            ready.append(document)
        else:
            document.status = "failed"
            document.error_message = "文档记录为 ready，但落盘处理文件缺失，请重新上传。"
            document.save(update_fields=["status", "error_message", "updated_at"])
    return ready


def _build_direct_evidence(documents: list[Document], citations: list[dict]) -> str:
    parts = []
    for document in documents:
        parts.append(f"[document:{document.id} {document.original_filename}]\n{Path(document.extracted_text_path).read_text(encoding='utf-8')}")
        citations.append({"document_id": document.id, "filename": document.original_filename, "mode": "direct_context"})
    return "\n\n".join(parts)


def _build_rag_evidence(question: str, documents: list[Document], citations: list[dict]) -> str:
    parts = []
    for item in retrieve_chunks(question, documents):
        chunk = item["chunk"]
        parts.append(f"[document:{chunk.document_id} chunk:{chunk.id} score:{item['score']:.4f}]\n{chunk.text}")
        citations.append({"document_id": chunk.document_id, "chunk_id": chunk.id, "filename": chunk.document.original_filename, "score": item["score"], "mode": "rag"})
    return "\n\n".join(parts)


def _build_messages(conversation: Conversation, question: str, evidence: str) -> list[dict]:
    history = "\n".join(f"{m.role}: {m.content}" for m in reversed(conversation.messages.order_by("-created_at")[:12]))
    system = "你是工业文档和合规资料 RAG 查询助手。回答必须基于给定证据，引用来源，不确定时说明需要人工法律或合规复核。"
    user = f"会话摘要：\n{conversation.summary or '无'}\n\n最近对话：\n{history or '无'}\n\n证据：\n{evidence or '无'}\n\n用户问题：{question}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]
