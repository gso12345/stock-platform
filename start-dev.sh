#!/usr/bin/env bash
# 서버(8000)와 화면(5173)을 함께 띄운다. Ctrl+C 로 둘 다 끈다.
# 처음 한 번은 README.md 의 '바로 띄워 보기' 대로 깔아 둔다.
set -euo pipefail
cd "$(dirname "$0")"

(cd backend && exec ./venv/bin/uvicorn app.main:app --reload --port 8000) &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT

cd frontend
npm run dev
