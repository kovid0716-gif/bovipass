#!/usr/bin/env bash
# BoviPass — запуск одной командой на macOS и Linux: ./start.sh
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"
export DEMO_USERS="${DEMO_USERS:-1}" REFERENCE_DATE="${REFERENCE_DATE:-auto}"
SEED_URL="https://drive.usercontent.google.com/download?id=19lOWk1jO-AmbXYkMWYss2VHPZbGN3t7T&export=download&confirm=t"
VENV=backend/.venv

PYTHON=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then PYTHON="$c"; break; fi
done
[ -n "$PYTHON" ] || { echo "Нужен Python 3.11 или новее: https://www.python.org/downloads/"; exit 1; }

[ -x "$VENV/bin/python" ] || { echo "[1/4] Создаю окружение Python..."; "$PYTHON" -m venv "$VENV"; }
if [ ! -f "$VENV/.installed" ]; then
  echo "[2/4] Устанавливаю зависимости сервера (один раз)..."
  "$VENV/bin/python" -m pip install -q --disable-pip-version-check -r backend/requirements.txt
  touch "$VENV/.installed"
fi

if command -v npm >/dev/null; then
  ( cd frontend; [ -d node_modules ] || { echo "[3/4] Устанавливаю зависимости интерфейса (один раз)..."; npm ci --no-audit --no-fund --loglevel=error; }
    echo "[3/4] Собираю интерфейс..."; npm run build --silent >/dev/null )
elif [ ! -f frontend/dist/index.html ]; then
  echo "Нужен Node.js (LTS): https://nodejs.org/"; exit 1
fi

if [ ! -f data/case1.xlsx ]; then
  export SEED_XLSX_URL="$SEED_URL"
  echo "[4/4] data/case1.xlsx нет — данные скачаются по ссылке организаторов."
fi

echo "Открываю http://localhost:$PORT  (вход: кнопка роли, пароль demo2026; остановка — Ctrl+C)"
( sleep 8; (command -v open >/dev/null && open "http://localhost:$PORT") || (command -v xdg-open >/dev/null && xdg-open "http://localhost:$PORT") || true ) &
exec "$VENV/bin/python" -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port "$PORT"
