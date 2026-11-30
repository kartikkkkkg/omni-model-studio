#!/bin/bash
# Omni Model Studio — start the server on http://localhost:8000
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment (.venv)..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

pip install -q -r requirements.txt

echo ""
echo "Omni Model Studio running at http://localhost:8000"
echo "Press Ctrl+C to stop."
echo ""
python3 server.py
