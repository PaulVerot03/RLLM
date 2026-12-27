#!/bin/sh
# Runs everything: tests, scenarios, report. Creates .venv the first time.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/python -c 'import pydantic' 2>/dev/null || .venv/bin/pip install -q -r requirements.txt
exec .venv/bin/python run_all.py
