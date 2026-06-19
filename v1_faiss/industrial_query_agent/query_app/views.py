"""页面视图。"""

import json
import time

from django.http import StreamingHttpResponse
from django.shortcuts import render

from query_app.models import Document
from query_app.progress import build_progress_payload


def workspace(request):
    """渲染 RAG 查询工作台。"""

    return render(request, "query_app/workspace.html")


def document_events(request, document_id: int):
    """SSE 进度流。

    worker 只负责更新数据库；SSE endpoint 每秒读取一次最新状态并推送给浏览器。
    如果浏览器或网络不支持 SSE，前端会回退到普通 HTTP polling。
    """

    def stream():
        last_payload = None
        while True:
            document = Document.objects.get(id=document_id)
            payload = build_progress_payload(document)
            encoded = json.dumps(payload, ensure_ascii=False)
            if encoded != last_payload:
                yield f"event: progress\ndata: {encoded}\n\n"
                last_payload = encoded
            if payload["stage"] in {"ready", "failed"} or payload["status"] in {"ready", "failed"}:
                break
            time.sleep(1)

    response = StreamingHttpResponse(stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
