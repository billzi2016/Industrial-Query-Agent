"""页面视图。"""

from django.shortcuts import render


def workspace(request):
    """渲染 RAG 查询工作台。"""

    return render(request, "query_app/workspace.html")
