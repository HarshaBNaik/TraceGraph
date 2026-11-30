#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m scripts.run_workbench --case data/case_alpha
printf '\nTraceGraph setup completed. Open outputs/case_alpha/dashboard.html in a browser.\n'
printf 'Or serve it locally with: python -m scripts.serve_dashboard --case case_alpha\n'
