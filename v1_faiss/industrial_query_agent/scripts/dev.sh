#!/usr/bin/env bash
set -euo pipefail

# 开发启动脚本：先迁移数据库，再启动 Django。
# 这样可以避免页面请求 /api/documents 时出现 no such table。
cd "$(dirname "$0")/.."

python manage.py migrate
python manage.py runserver "${1:-127.0.0.1:8000}"
