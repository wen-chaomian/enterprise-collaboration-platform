#!/bin/zsh
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"
PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN=python3
fi
export AFTER_SALES_HOST="${AFTER_SALES_HOST:-127.0.0.1}"
exec "$PYTHON_BIN" "$PROJECT_ROOT/backend/app.py"
