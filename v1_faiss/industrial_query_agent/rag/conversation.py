"""多轮对话压缩模块。"""

from rag.config import load_config
from rag.llm import chat
from rag.tokenizer import count_tokens


def maybe_compress_history(conversation) -> None:
    """超过 100k token 时压缩早期历史。"""

    cfg = load_config()["context"]
    threshold = int(cfg["conversation_compress_threshold_tokens"])
    keep_count = int(cfg["recent_turns_keep_raw"]) * 2
    messages = list(conversation.messages.order_by("created_at"))
    total = sum(m.token_count for m in messages) + count_tokens(conversation.summary or "")
    if total < threshold:
        conversation.total_tokens = total
        conversation.save(update_fields=["total_tokens", "updated_at"])
        return
    old = messages[:-keep_count] if len(messages) > keep_count else []
    if not old:
        return
    source = "\n\n".join(f"{m.role}: {m.content}" for m in old)
    summary = chat([{"role": "system", "content": "你是工业 RAG 会话记忆压缩器。"}, {"role": "user", "content": source}])
    conversation.summary = summary
    conversation.total_tokens = count_tokens(summary) + sum(m.token_count for m in messages[-keep_count:])
    conversation.save(update_fields=["summary", "total_tokens", "updated_at"])
