#!/bin/bash
# HumanTwin AI demo: Mac launcher (double-click in Finder, or run it in Terminal).
cd "$(dirname "$0")/app" || exit 1
echo ""
echo " HumanTwin AI demo"
echo " -----------------"

# 1) Python 3.11 or newer, and the packages (the first run needs internet, about 2 minutes)
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo " Python 3.12 is needed: https://www.python.org/downloads/macos/"
  read -p " Press Enter to close." _; exit 1
fi
if [ ! -x ".venv-mac/bin/python" ]; then
  echo " First run: setting up with $PY, please wait..."
  "$PY" -m venv .venv-mac || { echo " Could not create the environment."; read -p " Press Enter to close." _; exit 1; }
fi
.venv-mac/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt ladybug==0.23.1 \
  || { echo " Package install failed. Check the internet and try again."; read -p " Press Enter to close." _; exit 1; }

# 2) Qwen2.5-VL for food photos: Colab link, or Enter to skip (then meals are entered by hand, or Ollama is used if installed)
echo ""
if [ -z "$HT_VLM_URL" ]; then read -p " Paste the Colab link and press Enter (or just press Enter to skip): " HT_VLM_URL; fi
export HT_VLM_URL

# 3) This Mac's Wi-Fi address, for phones on the same network
IP=$(ipconfig getifaddr en0 2>/dev/null || echo 127.0.0.1)
echo ""
echo " App (login)         : http://127.0.0.1:8770/m"
echo " Demo home + stage   : http://127.0.0.1:8770/?base=http://$IP:8770"
echo " Phones (same Wi-Fi) : http://$IP:8770/m"
echo " Keep this window open. Close it (or press Ctrl+C) to stop the demo."
echo ""
(sleep 4; open "http://127.0.0.1:8770/m") &
cd backend && ../.venv-mac/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8770 --log-level warning
