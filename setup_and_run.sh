#!/usr/bin/env bash
# ==========================================================================
#  ChargeCast: one-command setup and start (macOS / Linux)
#  Run:  bash setup_and_run.sh
#    1) creates a private Python environment in .venv
#    2) installs the packages from requirements.txt
#    3) starts the forecast API (api.py)
#    4) opens the website at http://127.0.0.1:8000 when it is ready
#  Press Ctrl+C to stop. No API key or .env file is needed.
# ==========================================================================
set -e
cd "$(dirname "$0")"
PORT="${API_PORT:-8000}"
URL="http://127.0.0.1:${PORT}"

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

echo "[2/3] Installing packages (first time: a few minutes) ..."
if ! "$VPY" -m pip install -q --disable-pip-version-check -r requirements.txt; then
  echo "The exact versions did not install on this Python; trying the newest versions that fit ..."
  grep -v '^#' requirements.txt | sed 's/==.*//' | grep -v '^\s*$' > /tmp/chargecast_requirements.txt
  "$VPY" -m pip install -q --disable-pip-version-check -r /tmp/chargecast_requirements.txt
fi

if [ ! -f .venv/ml_installed.txt ]; then
  echo "[2b/3] Installing the Phase 3 model packages (XGBoost, Prophet, PyTorch; first time only) ..."
  if "$VPY" -m pip install -q --disable-pip-version-check -r requirements-ml.txt      || { grep -v -e '^#' -e '^-r' requirements-ml.txt | sed 's/==.*//' | grep -v '^\s*$' > /tmp/chargecast_requirements_ml.txt           && "$VPY" -m pip install -q --disable-pip-version-check -r /tmp/chargecast_requirements_ml.txt; }; then
    echo done > .venv/ml_installed.txt
  else
    echo "WARNING: the Phase 3 model packages did not install. The website still works."
  fi
fi

echo "[3/3] Starting the forecast API (fits the model, about 20 seconds) ..."
"$VPY" api.py &
API_PID=$!
trap 'kill $API_PID 2>/dev/null' EXIT INT TERM

for _ in $(seq 1 90); do
  if curl -s -f "$URL/api/health" >/dev/null 2>&1; then
    echo "Ready: $URL  (press Ctrl+C to stop)"
    (command -v open >/dev/null && open "$URL") || (command -v xdg-open >/dev/null && xdg-open "$URL") || true
    wait $API_PID
    exit 0
  fi
  if ! kill -0 $API_PID 2>/dev/null; then
    echo "The API stopped with an error (see above)."
    exit 1
  fi
  sleep 2
done
echo "The API has not answered after 3 minutes."
exit 1
