#!/usr/bin/env bash
# Chạy demo tại http://127.0.0.1:8000. Lần đầu sẽ cài thư viện, dựng vectơ và biên dịch giao diện.
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/uvicorn ]; then
  uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu
  uv pip install --python .venv/bin/python -r backend/requirements.txt
fi
[ -e runtime/embed/version/shard-00088.npy ] || .venv/bin/python backend/prepare.py
[ -d frontend/node_modules ] || (cd frontend && npm ci)
(cd frontend && npm run build)
exec .venv/bin/uvicorn app:app --app-dir backend --host 127.0.0.1 --port "${PORT:-8000}"
