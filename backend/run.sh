#!/bin/bash
echo "==================================================="
echo "            Starting Payent Backend API"
echo "==================================================="
cd "$(dirname "$0")"

PORT="${PORT:-8000}"

if [ -f "../.venv/bin/python" ]; then
    echo "[INFO] Activating virtual environment ../.venv on port $PORT"
    ../.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port "$PORT" --reload
elif [ -f "../.venv/Scripts/python" ]; then
    echo "[INFO] Activating virtual environment ../.venv on port $PORT"
    ../.venv/Scripts/python -m uvicorn main:app --host 0.0.0.0 --port "$PORT" --reload
else
    echo "[WARNING] Local virtual environment not found. Using system python on port $PORT..."
    python3 -m uvicorn main:app --host 0.0.0.0 --port "$PORT" --reload
fi
