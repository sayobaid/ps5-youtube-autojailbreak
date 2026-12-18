#!/usr/bin/env bash
# PS5 AutoJB for Linux and macOS (run ./install.sh first).
#   ./start.sh              start the web page on http://localhost:8731 (this computer only)
#   ./start.sh --lan        the same, open to every device on your network (the page has no login)
#   ./start.sh <args...>    run the script directly instead, e.g. ./start.sh --pair, ./start.sh status, ./start.sh
#                           run (power on + jailbreak), ./start.sh off, ./start.sh --help
# On Linux it runs with sudo, because Bluetooth power-on and reading the controller over USB need root.
# Set PS5_NO_SUDO=1 to skip that, PORT to change the port, PS5_AUTO_YT_DIR to keep the setup elsewhere.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="$ROOT/oneclick-youtube-autojailbreak"
PY="$ROOT/.venv/bin/python"
[ -x "$PY" ] || { echo "Not installed yet: run ./install.sh first." >&2; exit 1; }

# The setup (pairing keys) is kept in the user's home, also when running as root through sudo.
DATA="${PS5_AUTO_YT_DIR:-$HOME/.ps5-auto-yt-jailbreak}"
mkdir -p "$DATA"
ENVV=(PS5_AUTO_YT_DIR="$DATA" PS5_MANAGE_SCRIPT=0 PORT="${PORT:-8731}")

SUDO=()
if [ "$(uname -s)" = "Linux" ] && [ "$(id -u)" != "0" ] && [ "${PS5_NO_SUDO:-0}" != "1" ]; then
  SUDO=(sudo)
fi

if [ $# -eq 0 ] || [ "$1" = "--lan" ]; then
  if [ "${1:-}" = "--lan" ]; then
    ENVV+=(PS5_ALLOW_ALL=1)
    HOSTNAME_SHOWN="$(hostname)"
    echo "Web page: http://localhost:${PORT:-8731}  (and from other devices: http://${HOSTNAME_SHOWN%.local}.local:${PORT:-8731})"
  else
    echo "Web page: http://localhost:${PORT:-8731}   (use ./start.sh --lan to open it from other devices)"
  fi
  echo "Press Ctrl+C to stop."
  exec ${SUDO[@]+"${SUDO[@]}"} env "${ENVV[@]}" "$PY" -u "$APP/server.py"
else
  exec ${SUDO[@]+"${SUDO[@]}"} env "${ENVV[@]}" PS5_AUTO_YT_CMD="./start.sh" PS5_AUTO_YT_RUN_HINT="./start.sh run" "$PY" "$APP/ps5_youtube.py" "$@"
fi
