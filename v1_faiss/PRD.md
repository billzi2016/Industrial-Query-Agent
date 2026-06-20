# Industrial Query Agent PRD

## 1. 产品定位

Industrial Query Agent 是一个面向工业文档、贸易合规、进口限制、器件说明书和技术标准的本地 RAG 查询系统。

系统目标是让用户可以上传工业相关文档，例如标准、法规、清单、datasheet、manual、Markdown 或 TXT 文件，后台自动完成文本抽取、token 统计、切块、embedding 计算、向量索引保存，并通过本地 Ollama 模型进行多轮问答。

重点场景：

- 查询 OSFP、QSFP-DD、光模块、交换机、连接器等工业器件相关的法规、限制、进口要求和技术标准。
- 查询美国商务部、BIS、CBP、ITC、NIST、OSHA、FCC 等公开文件中的合规要求。
- 根据产品说明书、datasheet 和公开法规材料，辅助判断可能涉及的合规风险。
- 回答必须尽量给出来源文件、章节、页码或原文片段，不确定时明确提示需要人工法律或合规复核。

## 2. 核心原则

- KISS：先实现清晰、稳定、可维护的主流程，不提前做复杂架构。
- DRY：文档解析、token 统计、embedding、索引保存、模型调用等逻辑做成可复用模块。
- 本地优先：默认使用本机 Ollama 模型，不依赖外部闭源 API。
- 可追溯：每个回答尽量关联来源 chunk、源文件、页码、章节、文档 MD5。
- 可恢复：文档处理结果、text、chunk、embedding、FAISS 索引都要落盘保存。
- 增量处理：文档 MD5 未变化时，不重复解析、切块和计算 embedding。
- 可配置：模型、provider、阈值、chunk 参数、存储路径都写入配置文件。

## 3. 技术栈

- Web 框架：Django
- API 框架：Django Ninja
- 前端：Django Template + 原生 HTML/CSS/JS
- 本地模型服务：Ollama
- Embedding 模型：`qwen3-embedding:8b`
- 查询模型：`gpt-oss:120b`
- Tokenizer：`tiktoken` 的 `cl100k_base`
- 向量库：FAISS
- Embedding 文件保存：HDF5，使用 `h5py`
- 数据库：SQLite 起步，后续可切换 PostgreSQL
- 后台任务：Celery
- 默认任务模式：Celery filesystem broker，本地 demo 不强制 Redis，但需要 worker
- 可选任务 broker：Redis，仅在需要真实异步 worker 时启用
- 进度推送：SSE，前端保留 HTTP polling fallback
- 文档解析：
  - PDF：`pypdf` 或 `pdfplumber`
  - DOCX：`python-docx`
  - Markdown/TXT：直接读取
- 任务进度：Django 数据库状态表 + 前端轮询

## 4. Provider 设计

模型调用不要写死在业务逻辑中，统一通过 provider 层访问。Ollama 只是默认 provider，后续可以在 `config.yaml` 中切换到 OpenRouter 或其他 OpenAI-compatible provider。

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

建议配置文件：`config.yaml`

```yaml
app:
  name: Industrial Query Agent
  debug: true

storage:
  documents_dir: documents
  raw_dir: documents/raw
  processed_dir: documents/processed
  vector_dir: documents/vector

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
    batch_size: 64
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
  vector_store: faiss
  top_k: 8
  max_context_tokens_from_chunks: 40000

hdf5:
  compression: gzip
  compression_opts: 1

queue:
  provider: celery
  mode: filesystem   # filesystem | eager | redis
  filesystem_queue_dir: runtime/celery_queue
  broker_url: redis://localhost:6379/0
  result_backend: redis://localhost:6379/1

progress:
  transport: sse
  polling_fallback_seconds: 2
```

说明：

- HDF5 embedding 保存必须通过 `h5py` dataset 参数设置压缩，例如 `compression="gzip", compression_opts=1`。
- 不使用 Python `gzip` 库单独压缩 embedding 文件。
- `providers.chat.active` 用于切换查询模型 provider，可选 `ollama` 或 `openrouter`。
- `providers.embedding.active` 默认使用 `ollama`，第一版 embedding 仍优先走本地 `qwen3-embedding:8b`。
- `providers.embedding.batch_size` 默认 `64`，文档处理时按 batch 调 embedding provider，避免每个 chunk 单独请求 Ollama。
- OpenRouter API key 不写入 `config.yaml`，只写环境变量名。

`.env` 示例：

```text
OPENROUTER_API_KEY=your_openrouter_api_key
OPENROUTER_SITE_URL=http://localhost:8000
OPENROUTER_APP_NAME=Industrial Query Agent
```

Provider 接口需要包含：

- `embed(texts: list[str]) -> list[list[float]]`
- `chat(messages: list[dict], options: dict | None) -> str`
- `health_check() -> ProviderHealth`

## 5. Provider 健康检查

系统启动和页面查询前需要检查当前启用的 provider 状态。

Ollama 健康检查内容：

- Ollama 服务是否可访问：`GET /api/tags`
- Embedding 模型是否存在：`qwen3-embedding:8b`
- Chat 模型是否存在：`gpt-oss:120b`
- 模型不存在时，页面提示用户执行 `ollama pull <model>`
- 服务不可用时，页面提示 Ollama 未启动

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

## 6. 文档类型

上传需要支持：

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

## 7. 文档处理流程

上传后流程：

1. 保存原始文件到对应文档目录。
2. 计算文件 MD5。
3. 查询是否已有相同文档记录。
4. 如果 MD5 未变化：
   - 直接载入已保存的 text、chunks、embedding、FAISS 索引。
   - 不重新解析和计算。
5. 如果 MD5 变化：
   - 重新解析文档。
   - 保存抽取后的 text。
   - 用 `cl100k_base` 精确统计 token。
   - 按 token 切 chunk。
   - 计算 embedding。
   - 保存 HDF5 embedding。
   - 建立并保存 FAISS index。
   - 更新 metadata。

文档处理必须有进度状态，避免用户等待时不知道后台在做什么。

后台任务要求：

- 上传 API 只负责保存文件、创建 `Document` 和 `ProcessingJob`，然后提交 Celery task。
- v1 默认使用 Celery filesystem broker，不要求安装 Redis，但需要单独启动 Celery worker，这样上传请求会立即返回，SSE 能展示长 PDF 的真实处理中间状态。
- 测试环境强制使用 Celery eager 模式，不依赖 Redis 或 worker。
- 如果 `queue.mode=redis`，需要启动 Redis 和 Celery worker，适合长 PDF、批量上传和真实异步处理。
- 不使用 Django 内部 `threading.Thread` 处理文档，避免 SQLite 锁表、请求生命周期不清晰和测试不稳定。
- SQLite 保留为 v1 默认数据库；v2 只引入 PostgreSQL + pgvector 作为向量存储方案，不强制改变 v1 的任务与进度架构。
- Worker 每完成一个阶段都更新 ORM 中的 `ProcessingJob`，前端通过 SSE 接收进度事件。
- SSE 不可用或断开时，前端回退到 `/api/documents/{id}/progress` 轮询。

处理阶段：

- `uploaded`
- `hashing`
- `extracting_text`
- `counting_tokens`
- `chunking`
- `embedding`
- `building_faiss`
- `saving`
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

## 8. 文档目录结构

每个文档必须有独立文件夹，避免不同文档的 text、chunk、embedding、index 混在一起。

建议结构：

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
      embeddings/
        embeddings.h5
      faiss/
        index.faiss
      metadata/
        document.json
        processing.json
  samples/
```

`document.json` 示例：

```json
{
  "document_id": "doc_20260619_001",
  "original_filename": "qsfp-dd-hardware-spec.pdf",
  "md5": "example-md5",
  "file_type": ".pdf",
  "source_category": "device_manuals",
  "token_count": 82341,
  "chunk_count": 58,
  "created_at": "2026-06-19T10:00:00",
  "updated_at": "2026-06-19T10:05:00"
}
```

## 9. Token 与上下文策略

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

## 10. 多轮对话与压缩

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

## 11. RAG 查询流程

查询时流程：

1. 检查当前启用的 provider 健康状态。
2. 统计当前 conversation tokens。
3. 必要时压缩历史上下文。
4. 判断当前选中文档是否可以直塞。
5. 如果不能直塞：
   - 对用户问题计算 embedding。
   - 使用 FAISS 检索 top-k chunks。
   - 按 token budget 选择可放入上下文的 chunk。
6. 构造 prompt。
7. 调用 `gpt-oss:120b`。
8. 返回回答和引用来源。
9. 保存本轮问答、引用、token 使用量。

## 12. FAISS 与 Embedding 保存

每个文档单独保存：

- `embeddings.h5`
- `index.faiss`
- `chunks.jsonl`
- `document.json`

HDF5 保存要求：

- 使用 `h5py.File`
- embedding matrix 存 dataset
- dataset 使用 `compression="gzip"`
- dataset 使用 `compression_opts=1`
- 额外保存 chunk IDs、维度、模型名、生成时间

示意：

```python
dataset = h5.create_dataset(
    "embeddings",
    data=embedding_matrix,
    compression="gzip",
    compression_opts=1,
)
```

FAISS 保存要求：

- 每个文档独立 index。
- 后续可以增加全局 index。
- 每个 FAISS vector ID 必须能映射回 chunk ID。
- chunk ID 和 FAISS ID 映射保存到 metadata。

## 13. 前端页面需求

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
- FAISS 构建进度条

查询进度：

- 检查当前启用的 provider
- 构造上下文
- 检索文档
- 调用模型
- 生成回答

## 14. 后端接口草案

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

## 15. 数据模型草案

`Document`

- id
- original_filename
- file_path
- md5
- file_type
- source_category
- token_count
- chunk_count
- status
- progress
- error_message
- created_at
- updated_at

`DocumentChunk`

- id
- document_id
- chunk_index
- text
- token_start
- token_end
- token_count
- page_number
- section_title
- metadata

`Conversation`

- id
- title
- summary
- total_tokens
- created_at
- updated_at

`ChatMessage`

- id
- conversation_id
- role
- content
- token_count
- citations
- created_at

`ProcessingJob`

- id
- document_id
- stage
- progress
- current
- total
- error_message
- started_at
- updated_at
- finished_at

## 16. 建议项目文件树

```text
Industrial-Query-Agent/
  v1_faiss/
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
            embeddings/
            faiss/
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
        hdf5_store.py
        faiss_store.py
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

## 17. 回答规范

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

## 18. 代码注释规范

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
- `rag/hdf5_store.py`：解释 embedding 为什么用 `h5py` 的 `compression="gzip", compression_opts=1` 保存。
- `rag/faiss_store.py`：解释 FAISS index、vector ID 和 chunk ID 的映射关系。
- `query_app/api.py`：解释 Django Ninja 每个 API 的用途、输入输出和错误响应。
- `query_app/models.py`：解释模型字段含义，尤其是文档状态、进度、token 数和引用来源。
- `query_app/tasks.py`：解释后台任务阶段、进度条更新和异常处理。

README 要求：

- `README.md` 是英文版，面向英文读者说明项目用途、安装、运行和配置。
- `README_CN.md` 是中文版，面向中文读者说明项目用途、安装、运行和配置。
- 中文 README 需要说明本项目要求详尽中文注释，尤其是 RAG、provider、上下文压缩和向量检索部分。

## 19. 实施顺序

1. 创建 Django 项目骨架。
2. 创建 `config.yaml` 和配置读取模块。
3. 实现 provider 抽象和 Ollama provider。
4. 实现 provider 健康检查。
5. 接入 Django Ninja，定义健康检查、上传、进度和聊天 API。
6. 实现上传页面和拖拽上传。
7. 实现文档 MD5、目录创建和 metadata 保存。
8. 实现文档转 text。
9. 实现 `cl100k_base` token 统计。
10. 实现 token-aware chunking。
11. 实现 embedding 计算和进度记录。
12. 使用 HDF5 保存 embedding。
13. 使用 FAISS 保存向量索引。
14. 实现文档列表和处理进度条。
15. 实现 RAG 检索。
16. 实现短文档直塞逻辑。
17. 实现多轮对话。
18. 实现 100k token 阈值压缩。
19. 实现引用来源展示。
20. 下载并整理公开工业/合规文档。
21. 同步补充中文注释、中文 docstring、英文 README 和中文 README。
22. 做端到端测试和 UI 调整。

## 20. 非目标

第一版不做：

- 复杂权限系统。
- 多用户隔离。
- 云端部署。
- 自动法律结论判定。
- 自动购买或访问付费标准全文。
- 大规模分布式向量库。

第一版重点是把本地文档上传、增量处理、RAG 查询、多轮压缩、Ollama provider、进度条和可追溯引用跑通。
