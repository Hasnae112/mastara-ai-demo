#!/usr/bin/env sh
# Lance MASTARA AI sur ce poste (Linux, macOS). Joignable depuis cette machine seulement.
set -e
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || { python3.11 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt; }
echo "Ouvrez http://localhost:8501"
exec .venv/bin/python -m streamlit run app.py --server.address localhost --server.port 8501 --server.headless true
