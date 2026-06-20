# Industrial Query Agent v1 FAISS

本目录是 v1 FAISS 方案，用于实现本地优先的工业文档 RAG 查询系统。

当前版本已经实现 Django 页面、Django Ninja API、文件上传、Celery 后台任务、SSE 进度推送、token-aware 切块、Ollama embedding、HDF5 embedding 保存、FAISS 索引、多轮聊天入口和基础测试。

## 目录说明

- 产品文档：`PRD.md`
- 英文说明：`README.md`
- Django 项目：`industrial_query_agent/`
- Django 入口：`industrial_query_agent/manage.py`
- API 层：Django Ninja
- 后台任务：Celery
- 进度推送：SSE，断开时回退 HTTP polling
- 向量检索：FAISS
- Embedding 缓存：HDF5 + `h5py`

运行时文档数据保存在：

```text
industrial_query_agent/documents/
```

这个目录已经加入 `.gitignore`，因为上传的工业文档、抽取文本、embedding 和索引可能很大，也可能包含敏感资料。

## 快速启动

```bash
cd v1_faiss/industrial_query_agent
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

然后打开 `http://127.0.0.1:8000/`。

默认 v1 使用 Celery filesystem broker。本地不需要 Redis，但需要单独启动 Celery worker，长 PDF 才会真正异步处理，页面才能持续看到 SSE 进度。

终端 1：

```bash
cd v1_faiss/industrial_query_agent
python manage.py migrate
python manage.py runserver
```

终端 2：

```bash
cd v1_faiss/industrial_query_agent
celery -A industrial_query_agent worker -l info
```

单进程开发启动方式：

```bash
cd v1_faiss/industrial_query_agent
bash scripts/dev.sh
```

这个脚本会先执行 `migrate`，再启动 Django，避免出现 `no such table: query_app_document`。默认 filesystem 队列模式下，如果要处理文档，还需要另开终端启动 Celery worker。

如果 `8000` 端口被占用，可以换端口：

```bash
bash scripts/dev.sh 127.0.0.1:8001
```

如果想找到并停止占用 `8000` 的进程，在 macOS/Linux 上执行：

```bash
lsof -i :8000
kill <PID>
```

如果进程没有退出，再强制停止：

```bash
kill -9 <PID>
```

## 队列模式

默认队列模式：

```yaml
queue:
  provider: celery
  mode: filesystem
```

这个模式保留 SQLite，不强制 Redis，同时仍然使用真正的 Celery worker。

Celery 端口说明：

- Celery worker 默认不暴露 HTTP 端口。
- 默认 `filesystem` 模式下，Celery 使用 `runtime/celery_queue/` 里的本地队列文件。
- 队列目录刻意放在 `documents/` 外面，避免清理文档时误删正在运行的 worker broker 文件。
- 只有把 `queue.mode` 改成 `redis` 时才会用 Redis；Redis 默认端口通常是 `6379`。

如果要处理长 PDF、批量上传，或者需要真正异步的后台 worker，可以把 `config.yaml` 改成：

```yaml
queue:
  provider: celery
  mode: redis
```

然后分别启动 Django 和 Celery：

```bash
python manage.py runserver
celery -A industrial_query_agent worker -l info
```

测试时 Django 会自动强制 Celery eager 模式，不需要 Redis，也不需要 worker。Redis 在 v1 中是可选项，不是必装项。SQLite 仍然是 v1 默认数据库。

## 默认模型

默认使用 Ollama：

- Embedding：`qwen3-embedding:8b`
- Chat：`gpt-oss:120b`
- Embedding batch size：`64`

如需切换查询模型到 OpenRouter，修改 `config.yaml` 中的 `providers.chat.active`，并在 `.env` 中配置 `OPENROUTER_API_KEY`。
文档处理时会按 batch 调用 embedding provider。默认 batch size 是 `64`，如果本机 Ollama 压力过大或显存充足，可以在 `providers.embedding.batch_size` 调整。

示例：

```bash
cp .env.example .env
```

然后填写：

```text
OPENROUTER_API_KEY=...
```

## 支持文件

- PDF
- TXT
- Markdown
- DOCX

PDF 解析依赖 `pypdf`，已写入 `requirements.txt`。

## 页面交互

![Industrial Query Agent Web UI](WebUI.png)

- 左侧文档栏可以拖拽调整宽度。
- 右侧 Evidence 栏可以拖拽调整宽度。
- 处理失败的文档会显示删除按钮，可以直接从页面删除失败记录。
- 上传处理进度通过 SSE 推送；如果 SSE 断开，前端会自动回退到 HTTP 轮询。
- 进度消息会展示阶段、百分比、MD5、文件类型、token 数、chunk 数、当前 chunk、处理目录、Celery、HDF5 和 FAISS 等技术细节。

## 文档处理目录

处理后的文档按“安全文件名 + MD5 前缀”命名：

```text
documents/processed/<safe_filename>_<md5_prefix>/
  original/
  text/
  chunks/
  embeddings/
  faiss/
  metadata/
```

示例：

```text
documents/processed/arxiv_qsfp_fpga_1103_0128_d0b4463e/
```

这样比 `documents/processed/2/` 更容易人工识别，也能避免同名不同内容的文件冲突。

## 测试

运行 Django 测试：

```bash
cd v1_faiss/industrial_query_agent
python manage.py test query_app
```

测试目录：

```text
query_app/tests/
  test_api.py
  test_processing.py
```

测试会 mock 模型调用，不依赖真实 Ollama 或 OpenRouter。
测试中 Celery 自动使用 eager 模式，不需要 Redis 或 worker。

## 测试文档

仓库根目录可以放测试资料：

```text
test_docs/
```

这个目录已经加入 `.gitignore`。当前测试资料包括 NIST OT security、EAR Part 744 Markdown，以及公开 QSFP/OSFP 相关 PDF。

## 脏状态处理

如果 UI 里文档显示 `ready`，但本地生成文件被手工删除或测试清理掉，系统会检测缺失产物并把文档标记为 `failed`。

重新上传同一文件即可重新生成：

- 抽取文本
- chunks
- HDF5 embeddings
- FAISS index

失败记录可以在页面文档列表里点击删除按钮清理。

## 注释要求

本项目核心代码必须保留详尽中文注释和中文 docstring。重点说明 RAG 处理流程、MD5 增量判断、token 切块、provider 切换、上下文压缩、FAISS 检索和 HDF5 保存策略。
