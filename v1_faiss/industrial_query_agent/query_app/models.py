"""Django 数据模型。"""

from django.db import models


class Document(models.Model):
    """上传文档记录。"""

    original_filename = models.TextField()
    file_path = models.TextField()
    processed_dir = models.TextField(blank=True, default="")
    extracted_text_path = models.TextField(blank=True, default="")
    md5 = models.CharField(max_length=32, db_index=True)
    file_type = models.CharField(max_length=32)
    source_category = models.CharField(max_length=128, blank=True, default="")
    token_count = models.IntegerField(default=0)
    chunk_count = models.IntegerField(default=0)
    status = models.CharField(max_length=64, default="uploaded")
    progress = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.original_filename


class DocumentChunk(models.Model):
    """文档 chunk，正文在数据库，embedding/FAISS 落盘。"""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    chunk_index = models.IntegerField()
    text = models.TextField()
    token_start = models.IntegerField()
    token_end = models.IntegerField()
    token_count = models.IntegerField()
    page_number = models.IntegerField(blank=True, null=True)
    section_title = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "chunk_index"], name="unique_document_chunk_index")]


class Conversation(models.Model):
    """多轮对话。"""

    title = models.TextField(blank=True, default="")
    summary = models.TextField(blank=True, default="")
    total_tokens = models.IntegerField(default=0)
    is_pinned = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class ChatMessage(models.Model):
    """对话消息。"""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=32)
    content = models.TextField()
    token_count = models.IntegerField(default=0)
    citations = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)


class ProcessingJob(models.Model):
    """文档处理进度。"""

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="jobs")
    stage = models.CharField(max_length=64)
    progress = models.IntegerField(default=0)
    current_count = models.IntegerField(default=0)
    total_count = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    finished_at = models.DateTimeField(blank=True, null=True)
