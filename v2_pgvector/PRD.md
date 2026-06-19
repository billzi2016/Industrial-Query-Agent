# Industrial Query Agent PRD v2

## 1. 产品定位

Industrial Query Agent v2 是一个基于 Django、Ollama、PostgreSQL 和 pgvector 的工业文档 RAG 查询系统。

系统用于上传、解析和查询工业文档、美国进口限制材料、美国商务部限制清单、技术标准、器件说明书和 datasheet。用户可以围绕 OSFP、QSFP-DD、光模块、交换机、连接器等工业产品进行多轮问答，系统需要结合文档证据回答法规、标准、进口限制和技术合规问题。

重点场景：

- 查询 OSFP、QSFP-DD 等光通信器件可能涉及的美国法规、进口限制、限制清单和技术标准。
- 上传 datasheet、manual、PDF 标准、Markdown 或 TXT 文件后自动构建可检索知识库。
- 对短文档直接放入模型上下文，对长文档使用 pgvector 检索后再回答。
- 多轮对话持续保留上下文，超过阈值后自动压缩历史。
- 回答必须带来源，不能编造法规和法律结论。

## 2. 核心原则

- KISS：用 Django + PostgreSQL + pgvector 完成主流程，避免不必要的额外组件。
- DRY：文档解析、token 统计、切块、embedding、provider 调用、检索逻辑都做成复用模块。
- 本地优先：默认通过本机 Ollama 调用 embedding 和 chat 模型。
- 可追溯：每个回答关联 chunk、源文件、页码、章节、文档 MD5。
- 增量处理：MD5 未变化时复用已有 text、chunks 和 embeddings。
- 可配置：模型、provider、token 阈值、chunk 参数、数据库、存储路径都写入 `config.yaml`。
- 可观察：上传、解析、切块、embedding、入库、查询都要有进度提示。

## 3. 技术栈

- Web 框架：Django
- API 框架：Django Ninja
- 前端：Django Template + 原生 HTML/CSS/JS
- 数据库：PostgreSQL
- 向量检索：pgvector
- 本地模型服务：Ollama
- Embedding 模型：`qwen3-embedding:8b`
- 查询模型：`gpt-oss:120b`
- Tokenizer：`tiktoken` 的 `cl100k_base`
- 文档解析：
  - PDF：`pypdf` 或 `pdfplumber`
  - DOCX：`python-docx`
  - Markdown/TXT：直接读取
- 配置文件：`config.yaml`

## 4. PostgreSQL 与 pgvector 安装

### 4.1 macOS Homebrew 安装

```bash
brew install postgresql@16
brew install pgvector
brew services start postgresql@16
```

创建数据库：

```bash
createdb industrial_query_agent
```

进入数据库：

```bash
psql industrial_query_agent
```

启用扩展：

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

确认扩展：

```sql
\dx
```

### 4.2 Docker 安装

可选使用带 pgvector 的 PostgreSQL 镜像：

```bash
docker run --name industrial-query-postgres \
  -e POSTGRES_DB=industrial_query_agent \
  -e POSTGRES_USER=industrial \
  -e POSTGRES_PASSWORD=industrial \
  -p 5432:5432 \
  -d pgvector/pgvector:pg16
```

进入数据库：

```bash
docker exec -it industrial-query-postgres psql -U industrial -d industrial_query_agent
```

启用扩展：

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

## 5. Python 依赖

建议依赖：

```text
Django
django-ninja
psycopg[binary]
pgvector
PyYAML
requests
tiktoken
pypdf
pdfplumber
python-docx
numpy
```

说明：

- `django-ninja` 用于定义健康检查、上传、进度和聊天 API。
- `psycopg[binary]` 用于 Django 连接 PostgreSQL。
- `pgvector` 提供 Python/Django 集成。
- `tiktoken` 用于 `cl100k_base` 精确 token 统计。
- 文档解析库按文件类型使用。

## 6. Django 数据库配置

`settings.py` 示例：

```python
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "industrial_query_agent",
        "USER": "industrial",
        "PASSWORD": "industrial",
        "HOST": "localhost",
        "PORT": "5432",
    }
}
```

生产环境应从环境变量或配置文件读取，不要把密码写死在代码里。

## 7. config.yaml

```yaml
app:
  name: Industrial Query Agent
  debug: true

database:
  engine: postgresql
  name: industrial_query_agent
  user: industrial
  password: industrial
  host: localhost
  port: 5432

storage:
  documents_dir: documents
  raw_dir: documents/raw
  processed_dir: documents/processed

tokenizer:
  name: cl100k_base

context:
  model_max_tokens: 128000
  safe_working_tokens: 100000
  direct_context_threshold_tokens: 64000
  conversation_compress_threshold_tokens: 100000
  reserved_answer_tokens: 12000
  reserved_system_tokens: 4000
  recent_turns_keep_raw: 6

chunking:
  chunk_size_tokens: 1600
  chunk_overlap_tokens: 240

providers:
  embedding:
    active: ollama
    ollama:
      base_url: http://localhost:11434
      model: qwen3-embedding:8b
      timeout_seconds: 120
  chat:
    active: ollama
    ollama:
      base_url: http://localhost:11434
      model: gpt-oss:120b
      timeout_seconds: 300
    openrouter:
      base_url: https://openrouter.ai/api/v1
      api_key_env: OPENROUTER_API_KEY
      model: openai/gpt-oss-120b
      timeout_seconds: 300
      site_url_env: OPENROUTER_SITE_URL
      app_name_env: OPENROUTER_APP_NAME

retrieval:
  vector_store: pgvector
  distance: cosine
  top_k: 8
  max_context_tokens_from_chunks: 40000
```

说明：

- `providers.chat.active` 用于切换查询模型 provider，可选 `ollama` 或 `openrouter`。
- `providers.embedding.active` 默认使用 `ollama`，embedding 优先走本地 `qwen3-embedding:8b`。
- OpenRouter API key 不写入 `config.yaml`，只写环境变量名。

`.env` 示例：

```text
OPENROUTER_API_KEY=your_openrouter_api_key
OPENROUTER_SITE_URL=http://localhost:8000
OPENROUTER_APP_NAME=Industrial Query Agent
```

## 8. Provider 设计

模型调用统一通过 provider 层访问，业务代码不直接调用 Ollama 或 OpenRouter。Ollama 是默认本地 provider，OpenRouter 是可选远程 provider，两者通过 `config.yaml` 切换。

默认 provider：

- `ollama_embedding`
- `ollama_chat`

明确支持的 provider：

- `ollama`
- `openrouter`
- OpenAI-compatible endpoint
- vLLM
- llama.cpp server
- 自定义 HTTP 模型服务

Provider 接口需要包含：

- `embed(texts: list[str]) -> list[list[float]]`
- `chat(messages: list[dict], options: dict | None) -> str`
- `health_check() -> ProviderHealth`

## 9. Provider 健康检查

系统启动和查询前需要检查当前启用的 provider 状态。

Ollama 健康检查内容：

- Ollama 服务是否可访问：`GET /api/tags`
- Embedding 模型是否存在：`qwen3-embedding:8b`
- Chat 模型是否存在：`gpt-oss:120b`
- 模型不存在时提示用户执行 `ollama pull <model>`
- 服务不可用时提示 Ollama 未启动

OpenRouter 健康检查内容：

- `.env` 中是否存在 `OPENROUTER_API_KEY`
- OpenRouter base URL 是否可访问
- 当前配置的 OpenRouter 模型名是否存在或接口是否可调用
- API key 缺失时，页面提示用户配置 `.env`

页面状态提示：

- `Ollama connected`
- `Embedding model ready`
- `Chat model ready`
- `OpenRouter connected`
- `OpenRouter API key missing`
- `Ollama unavailable`
- `Model missing`

## 10. 文档类型与来源

上传支持：

- `.pdf`
- `.txt`
- `.md`
- `.docx`

后续可扩展：

- `.csv`
- `.html`
- `.xlsx`

文档来源建议：

- 美国商务部/BIS：
  - Entity List
  - Denied Persons List
  - Unverified List
  - Military End User List
- 美国进口限制：
  - CBP import guidance
  - UFLPA Entity List
  - forced labor related guidance
- 贸易与税则：
  - USITC Harmonized Tariff Schedule
  - HTS guidance
- 工业与安全：
  - OSHA
  - NIST
  - FCC
  - UL/IEC/ISO 公开说明材料
- 器件资料：
  - OSFP manual
  - QSFP-DD manual
  - optical transceiver datasheet
  - Ethernet switch manual
  - industrial connector datasheet

下载公开文件和写入 `documents/` 需要后续单独确认。

## 11. 文档处理流程

上传后流程：

1. 保存原始文件。
2. 计算文件 MD5。
3. 查询数据库中是否已有相同 MD5 的文档。
4. 如果 MD5 未变化：
   - 复用已有 text、chunks、embedding 记录。
   - 不重新解析和计算。
5. 如果 MD5 变化：
   - 重新解析文档。
   - 保存抽取后的 text。
   - 使用 `cl100k_base` 精确统计 token。
   - 按 token 切 chunk。
   - 调用 embedding provider 计算每个 chunk 的 embedding。
   - 将 chunk text、metadata、embedding 写入 PostgreSQL。
   - 更新文档状态和处理进度。

文档处理阶段：

- `uploaded`
- `hashing`
- `extracting_text`
- `counting_tokens`
- `chunking`
- `embedding`
- `saving_to_database`
- `ready`
- `failed`

每个阶段记录：

- 当前状态
- 百分比进度
- 当前处理 chunk 数
- 总 chunk 数
- 错误信息
- 开始时间
- 更新时间

## 12. 文档目录结构

每个文档仍然有独立文件夹保存原始文件、抽取文本和 metadata。向量数据主存储在 PostgreSQL。

```text
documents/
  raw/
    standards/
    us_commerce/
    import_restrictions/
    device_manuals/
    datasheets/
    uploads/
  processed/
    <document_id>/
      original/
        source.pdf
      text/
        extracted.txt
      chunks/
        chunks.jsonl
      metadata/
        document.json
        processing.json
  samples/
```

## 13. 数据表设计

### 13.1 documents

```sql
CREATE TABLE documents (
  id BIGSERIAL PRIMARY KEY,
  document_uid TEXT UNIQUE NOT NULL,
  original_filename TEXT NOT NULL,
  file_path TEXT NOT NULL,
  extracted_text_path TEXT,
  md5 TEXT NOT NULL,
  file_type TEXT NOT NULL,
  source_category TEXT,
  token_count INTEGER DEFAULT 0,
  chunk_count INTEGER DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'uploaded',
  progress INTEGER NOT NULL DEFAULT 0,
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 13.2 document_chunks

假设 embedding 维度为 `N`，建表时需要替换成实际维度。

```sql
CREATE TABLE document_chunks (
  id BIGSERIAL PRIMARY KEY,
  document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  text TEXT NOT NULL,
  embedding vector(N) NOT NULL,
  token_start INTEGER NOT NULL,
  token_end INTEGER NOT NULL,
  token_count INTEGER NOT NULL,
  page_number INTEGER,
  section_title TEXT,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(document_id, chunk_index)
);
```

需要先确认 `qwen3-embedding:8b` 返回的 embedding 维度，然后将 `vector(N)` 固定下来。模型变更或维度变更时，需要重算 embeddings。

### 13.3 conversations

```sql
CREATE TABLE conversations (
  id BIGSERIAL PRIMARY KEY,
  title TEXT,
  summary TEXT,
  total_tokens INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 13.4 chat_messages

```sql
CREATE TABLE chat_messages (
  id BIGSERIAL PRIMARY KEY,
  conversation_id BIGINT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  token_count INTEGER NOT NULL DEFAULT 0,
  citations JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

### 13.5 processing_jobs

```sql
CREATE TABLE processing_jobs (
  id BIGSERIAL PRIMARY KEY,
  document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  stage TEXT NOT NULL,
  progress INTEGER NOT NULL DEFAULT 0,
  current_count INTEGER NOT NULL DEFAULT 0,
  total_count INTEGER NOT NULL DEFAULT 0,
  error_message TEXT,
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ
);
```

## 14. pgvector 索引

小数据量可以先不建复杂索引，直接查询。文档和 chunk 变多后再创建索引。

Cosine distance HNSW 示例：

```sql
CREATE INDEX document_chunks_embedding_hnsw_cosine
ON document_chunks
USING hnsw (embedding vector_cosine_ops);
```

查询时可以设置：

```sql
SET hnsw.ef_search = 100;
```

如果使用 IVFFlat，需要先有一定数据量，并执行 `ANALYZE`：

```sql
CREATE INDEX document_chunks_embedding_ivfflat_cosine
ON document_chunks
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

ANALYZE document_chunks;
```

第一版 v2 建议优先 HNSW，配置少，适合增量写入后的检索体验。

## 15. pgvector 查询方式

Cosine distance top-k：

```sql
SELECT
  id,
  document_id,
  chunk_index,
  text,
  metadata,
  1 - (embedding <=> %(query_embedding)s::vector) AS similarity
FROM document_chunks
ORDER BY embedding <=> %(query_embedding)s::vector
LIMIT 8;
```

限制在某些文档内查询：

```sql
SELECT
  id,
  document_id,
  chunk_index,
  text,
  metadata,
  1 - (embedding <=> %(query_embedding)s::vector) AS similarity
FROM document_chunks
WHERE document_id = ANY(%(document_ids)s)
ORDER BY embedding <=> %(query_embedding)s::vector
LIMIT 8;
```

带 token budget 的流程：

1. SQL 先取 top-k 或 top-n。
2. Python 按 similarity 排序结果。
3. 逐条累计 `token_count`。
4. 不超过 `max_context_tokens_from_chunks` 时加入 prompt。
5. 超过预算的 chunk 跳过。

## 16. Django ORM 示例

模型字段示例：

```python
from django.db import models
from pgvector.django import VectorField


class Document(models.Model):
    document_uid = models.CharField(max_length=128, unique=True)
    original_filename = models.TextField()
    file_path = models.TextField()
    extracted_text_path = models.TextField(blank=True, null=True)
    md5 = models.CharField(max_length=32)
    file_type = models.CharField(max_length=32)
    source_category = models.CharField(max_length=128, blank=True, null=True)
    token_count = models.IntegerField(default=0)
    chunk_count = models.IntegerField(default=0)
    status = models.CharField(max_length=64, default="uploaded")
    progress = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class DocumentChunk(models.Model):
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    chunk_index = models.IntegerField()
    text = models.TextField()
    embedding = VectorField(dimensions=0)  # 实现时替换为实际维度
    token_start = models.IntegerField()
    token_end = models.IntegerField()
    token_count = models.IntegerField()
    page_number = models.IntegerField(blank=True, null=True)
    section_title = models.TextField(blank=True, null=True)
    metadata = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["document", "chunk_index"],
                name="unique_document_chunk_index",
            )
        ]
```

注意：`VectorField(dimensions=0)` 只是占位说明，实际代码必须填入模型返回的固定维度。

## 17. Token 与上下文策略

必须使用 `cl100k_base` 精确统计 token。

不能使用：

- 字符数估算
- 页数估算
- 简单按字数估算

上下文限制：

- 模型理论上下文：约 `128k tokens`
- 系统安全工作窗口：`100k tokens`
- 短文档直塞阈值：小于 `64k tokens`
- 多轮对话压缩触发阈值：`100k tokens`

短文档策略：

- 如果用户选择的文档或检索上下文小于 `64k tokens`，可以直接塞入 `gpt-oss:120b`。
- 仍然需要预留 system prompt、用户问题、多轮历史和回答空间。

长文档策略：

- 超过 `64k tokens` 的文档不直接塞入模型。
- 使用 token-aware chunking。
- 默认 chunk size：`1600 tokens`
- 默认 overlap：`240 tokens`
- chunk 参数必须可配置。

## 18. 多轮对话与压缩

系统需要支持多轮对话。

每个 conversation 保存：

- 原始用户问题
- 模型回答
- 检索到的 chunk 引用
- 使用的文档 ID
- token 使用量
- conversation summary

上下文构造顺序：

1. system prompt
2. conversation summary
3. 最近若干轮原始对话
4. 当前问题
5. 检索 chunk 或短文档全文
6. 引用来源 metadata

当上下文 token 接近或超过 `100k tokens` 时：

- 使用 `gpt-oss:120b` 压缩早期历史。
- 最近 `6` 轮对话保留原文。
- 压缩结果保存到 conversation summary。
- 后续轮次使用 summary + 最近原文继续对话。

压缩内容必须保留：

- 用户长期目标
- 已确认事实
- 产品型号和关键词，例如 OSFP、QSFP-DD
- 已引用的重要法规、清单、标准
- 用户明确偏好
- 未解决问题
- 不能丢失的约束条件

## 19. RAG 查询流程

查询时流程：

1. 检查当前启用的 provider 健康状态。
2. 统计当前 conversation tokens。
3. 必要时压缩历史上下文。
4. 判断当前选中文档是否可以直塞。
5. 如果不能直塞：
   - 对用户问题计算 embedding。
   - 使用 pgvector 检索 top-k chunks。
   - 按 token budget 选择可放入上下文的 chunk。
6. 构造 prompt。
7. 调用 `gpt-oss:120b`。
8. 返回回答和引用来源。
9. 保存本轮问答、引用、token 使用量。

## 20. 前端页面需求

首页就是可用工作台，不做营销页。

布局建议：

- 左侧：文档区
  - 拖拽上传
  - 点击上传
  - 文件类型提示
  - 文档列表
  - 文档处理状态
  - 进度条
- 中间：聊天区
  - 多轮对话
  - 输入框
  - 发送按钮
  - 回答流式显示可作为后续增强
- 右侧：证据区
  - 命中的 chunk
  - 来源文件
  - 页码/章节
  - token 使用情况
  - 当前模式：direct context 或 RAG
  - Provider 健康状态

上传进度：

- 文件上传进度条
- 文档解析进度条
- embedding 计算进度条
- 数据库写入进度条

查询进度：

- 检查当前启用的 provider
- 构造上下文
- 检索文档
- 调用模型
- 生成回答

## 21. 后端接口草案

接口层使用 Django Ninja。页面仍使用 Django Template，上传、进度、聊天、健康检查等 JSON API 统一挂到 Ninja API router。

```text
GET  /                  # 工作台页面
GET  /health/providers/ # Provider 健康检查
POST /documents/upload/ # 上传文档
GET  /documents/        # 文档列表
GET  /documents/<id>/   # 文档详情
GET  /documents/<id>/progress/ # 处理进度
POST /chat/             # 多轮查询
GET  /chat/<id>/        # 会话详情
POST /chat/<id>/compress/ # 手动触发上下文压缩
```

## 22. 建议项目文件树

```text
Industrial-Query-Agent/
  v2_pgvector/
    PRD.md
    README.md        # 英文版项目说明
    README_CN.md     # 中文版项目说明
    industrial_query_agent/
      manage.py
      config.yaml
      requirements.txt
      documents/
        raw/
          standards/
          us_commerce/
          import_restrictions/
          device_manuals/
          datasheets/
          uploads/
        processed/
          <document_id>/
            original/
            text/
            chunks/
            metadata/
        samples/
      rag/
        __init__.py
        config.py
        providers/
          __init__.py
          base.py
          ollama.py
          openrouter.py
        health.py
        tokenizer.py
        loaders.py
        chunker.py
        embeddings.py
        pgvector_store.py
        retriever.py
        llm.py
        conversation.py
        processing.py
      query_app/
        __init__.py
        models.py
        api.py
        schemas.py
        views.py
        urls.py
        forms.py
        services.py
        tasks.py
        templates/
          query_app/
            workspace.html
        static/
          query_app/
            app.css
            app.js
      industrial_query_agent/
        __init__.py
        settings.py
        urls.py
        wsgi.py
        asgi.py
```

## 23. 回答规范

对工业和合规问题，模型回答必须：

- 说明结论依据。
- 给出引用来源。
- 标注不确定性。
- 不编造法规编号、清单名称或法律结论。
- 对进口、出口、制裁、限制清单、供应商合规问题提示需要人工复核。

示例问题：

- OSFP 光模块进口美国需要遵守哪些法规？
- QSFP-DD 模块是否涉及美国商务部限制清单？
- 如果供应商在 Entity List 上，我还能采购吗？
- 这个 datasheet 里的产品可能对应哪些 HS Code 或 ECCN 线索？
- 这个设备说明书里是否有安全认证或 FCC 合规要求？

## 24. 代码注释规范

后续实现代码时，必须提供详尽的中文注释和中文 docstring。注释目标是帮助开发者理解业务意图、边界条件和设计原因，而不是简单复述代码。

总体要求：

- Python 模块顶部必须写中文模块说明，解释该文件负责什么、不负责什么。
- 复杂函数和类必须写中文 docstring，说明输入、输出、异常、关键副作用。
- 核心业务流程必须写中文块注释，解释为什么这样处理。
- 简单 import、变量赋值、显而易见的 return 不需要机械注释。
- 注释必须和代码同步维护，不能保留过期解释。

必须重点注释的模块：

- `rag/tokenizer.py`：解释为什么必须使用 `cl100k_base` 精确统计 token，不能用字符数估算。
- `rag/chunker.py`：解释 chunk size、overlap、token 边界和 metadata 保留策略。
- `rag/processing.py`：解释上传、MD5 判断、增量处理、进度更新和失败恢复。
- `rag/providers/base.py`：解释 provider 抽象边界，以及 Ollama/OpenRouter 如何切换。
- `rag/providers/ollama.py` 和 `rag/providers/openrouter.py`：解释请求格式、健康检查、超时和错误处理。
- `rag/conversation.py`：解释多轮对话上下文预算、100k token 压缩阈值、最近轮次保留策略。
- `rag/pgvector_store.py`：解释 pgvector 写入、相似度查询、索引选择和 token budget 过滤。
- `query_app/api.py`：解释 Django Ninja 每个 API 的用途、输入输出和错误响应。
- `query_app/models.py`：解释模型字段含义，尤其是文档状态、进度、token 数、embedding 维度和引用来源。
- `query_app/tasks.py`：解释后台任务阶段、进度条更新和异常处理。

README 要求：

- `README.md` 是英文版，面向英文读者说明项目用途、安装、运行和配置。
- `README_CN.md` 是中文版，面向中文读者说明项目用途、安装、运行和配置。
- 中文 README 需要说明本项目要求详尽中文注释，尤其是 RAG、provider、上下文压缩和 pgvector 检索部分。

## 25. 实施顺序

1. 安装 PostgreSQL 和 pgvector。
2. 创建数据库并启用 `vector` extension。
3. 创建 Django 项目骨架。
4. 创建 `config.yaml` 和配置读取模块。
5. 配置 Django 连接 PostgreSQL。
6. 实现 provider 抽象和 Ollama provider。
7. 实现 provider 健康检查。
8. 接入 Django Ninja，定义健康检查、上传、进度和聊天 API。
9. 创建 Document、DocumentChunk、Conversation、ChatMessage、ProcessingJob 模型。
10. 实现上传页面和拖拽上传。
11. 实现文档 MD5、目录创建和 metadata 保存。
12. 实现文档转 text。
13. 实现 `cl100k_base` token 统计。
14. 实现 token-aware chunking。
15. 实现 embedding 计算和进度记录。
16. 将 chunks 和 embeddings 写入 PostgreSQL。
17. 创建 pgvector 检索逻辑。
18. 实现文档列表和处理进度条。
19. 实现短文档直塞逻辑。
20. 实现多轮对话。
21. 实现 100k token 阈值压缩。
22. 实现引用来源展示。
23. 下载并整理公开工业/合规文档。
24. 同步补充中文注释、中文 docstring、英文 README 和中文 README。
25. 做端到端测试和 UI 调整。

## 26. 非目标

第一版 v2 不做：

- 复杂权限系统。
- 多用户隔离。
- 云端部署。
- 自动法律结论判定。
- 自动购买或访问付费标准全文。
- 大规模分布式任务队列。

第一版 v2 重点是把 PostgreSQL + pgvector、本地 Ollama、文档上传、增量处理、RAG 查询、多轮压缩、进度条和可追溯引用跑通。
