#!/usr/bin/env bash
set -e

echo "Starting CareerAssist..."

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is required (Python 3.9+)."
  exit 1
fi

python3 -m pip install -q -r requirements.txt

if [ "${SKIP_TESTS:-0}" != "1" ]; then
  echo "Running test suite..."
  python3 -m pytest -q || echo "Warning: some tests reported failures."
fi

echo ""
echo "CareerAssist is running at http://localhost:5000"
echo "  Home:             http://localhost:5000/"
echo "  Workspace:        http://localhost:5000/app"
echo "  Resume Lab:       http://localhost:5000/app/resume-lab"
echo "  Guidance Hub:     http://localhost:5000/guidance/"
echo "  ATS Diagnostics:  http://localhost:5000/features/ats-detection"
echo ""
python3 app.py
