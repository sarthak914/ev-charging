#!/usr/bin/env bash
# ==========================================================================
#  EV charging demand project: one-command setup (macOS / Linux)
#  Run:  bash setup_and_run.sh
#    1) creates a private Python environment in .venv
#    2) installs every package from requirements.txt
#    3) opens JupyterLab with the Phase 1 / 2 / 3 notebooks
#  Press Ctrl+C to stop. No API key or .env file is needed.
# ==========================================================================
set -e
cd "$(dirname "$0")"

PY="$(command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
  echo "Python 3 was not found. Install it from https://www.python.org/downloads/ and run this again."
  exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "[1/3] Creating a virtual environment in .venv ..."
  "$PY" -m venv .venv
fi
VPY=.venv/bin/python

if [ ! -f .venv/installed.txt ]; then
  echo "[2/3] Installing packages (first time only, about 10 minutes) ..."
  if ! "$VPY" -m pip install -q --disable-pip-version-check -r requirements.txt; then
    echo "The exact versions did not install on this Python; trying the newest versions that fit ..."
    grep -v '^#' requirements.txt | sed 's/==.*//' | grep -v '^[[:space:]]*$' > /tmp/ev_charging_requirements.txt
    "$VPY" -m pip install -q --disable-pip-version-check -r /tmp/ev_charging_requirements.txt
  fi
  echo done > .venv/installed.txt
fi

echo "[3/3] Opening JupyterLab. Run the notebooks in order: Phase 1, Phase 2, Phase 3."
exec "$VPY" -m jupyter lab
