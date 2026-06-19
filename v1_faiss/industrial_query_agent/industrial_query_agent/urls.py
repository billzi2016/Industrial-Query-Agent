"""项目 URL 配置：页面使用 Django Template，JSON 接口使用 Django Ninja。"""

from django.contrib import admin
from django.urls import path
from query_app.api import api
from query_app.views import document_events, workspace

urlpatterns = [
    path("", workspace, name="workspace"),
    path("admin/", admin.site.urls),
    path("api/documents/<int:document_id>/events", document_events, name="document_events"),
    path("api/", api.urls),
]
