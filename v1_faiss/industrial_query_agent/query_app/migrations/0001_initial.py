import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Conversation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.TextField(blank=True, default="")),
                ("summary", models.TextField(blank=True, default="")),
                ("total_tokens", models.IntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("original_filename", models.TextField()),
                ("file_path", models.TextField()),
                ("processed_dir", models.TextField(blank=True, default="")),
                ("extracted_text_path", models.TextField(blank=True, default="")),
                ("md5", models.CharField(db_index=True, max_length=32)),
                ("file_type", models.CharField(max_length=32)),
                ("source_category", models.CharField(blank=True, default="", max_length=128)),
                ("token_count", models.IntegerField(default=0)),
                ("chunk_count", models.IntegerField(default=0)),
                ("status", models.CharField(default="uploaded", max_length=64)),
                ("progress", models.IntegerField(default=0)),
                ("error_message", models.TextField(blank=True, default="")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
        ),
        migrations.CreateModel(
            name="ChatMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(max_length=32)),
                ("content", models.TextField()),
                ("token_count", models.IntegerField(default=0)),
                ("citations", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="query_app.conversation")),
            ],
        ),
        migrations.CreateModel(
            name="DocumentChunk",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("chunk_index", models.IntegerField()),
                ("text", models.TextField()),
                ("token_start", models.IntegerField()),
                ("token_end", models.IntegerField()),
                ("token_count", models.IntegerField()),
                ("page_number", models.IntegerField(blank=True, null=True)),
                ("section_title", models.TextField(blank=True, default="")),
                ("metadata", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("document", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="chunks", to="query_app.document")),
            ],
        ),
        migrations.CreateModel(
            name="ProcessingJob",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("stage", models.CharField(max_length=64)),
                ("progress", models.IntegerField(default=0)),
                ("current_count", models.IntegerField(default=0)),
                ("total_count", models.IntegerField(default=0)),
                ("error_message", models.TextField(blank=True, default="")),
                ("started_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("document", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="jobs", to="query_app.document")),
            ],
        ),
        migrations.AddConstraint(
            model_name="documentchunk",
            constraint=models.UniqueConstraint(fields=("document", "chunk_index"), name="unique_document_chunk_index"),
        ),
    ]
