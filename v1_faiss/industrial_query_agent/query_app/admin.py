"""Django admin 注册。"""

from django.contrib import admin

from query_app.models import ChatMessage, Conversation, Document, DocumentChunk, ProcessingJob

admin.site.register(Document)
admin.site.register(DocumentChunk)
admin.site.register(Conversation)
admin.site.register(ChatMessage)
admin.site.register(ProcessingJob)
