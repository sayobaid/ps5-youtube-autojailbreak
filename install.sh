#!/usr/bin/env bash
# PS5 AutoJB installer for Linux and macOS: creates .venv next to this file and installs the dependencies.
# Usage: ./install.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="$ROOT/oneclick-youtube-autojailbreak"
VENV="$ROOT/.venv"
OS="$(uname -s)"

say() { printf '\033[1m==>\033[0m %s\n' "$*"; }
die() { printf '\033[31mError:\033[0m %s\n' "$*" >&2; exit 1; }

# 1. Python 3.10+ (3.12 preferred: every dependency has ready-built wheels for it)
PY=""
for c in python3.12 python3.13 python3.11 python3.10 python3.14 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$(command -v "$c")"; break
  fi
done
if [ -z "$PY" ]; then
  if [ "$OS" = "Darwin" ]; then die "Python 3.10 or newer is needed. Install it with: brew install python@3.12"
  else die "Python 3.10 or newer is needed. Install it with: sudo apt install python3 python3-venv"; fi
fi
say "Using $("$PY" --version) ($PY)"

# 2. Linux: libusb (reads the controller over USB during pairing) and the venv module
if [ "$OS" = "Linux" ]; then
  if ! ldconfig -p 2>/dev/null | grep -q 'libusb-1.0'; then
    if command -v apt-get >/dev/null 2>&1; then
      say "Installing libusb (needs sudo)"
      sudo apt-get install -y libusb-1.0-0
    else
      say "Install libusb-1.0 with your package manager (needed for pairing the controller over USB)"
    fi
  fi
  if ! "$PY" -c 'import ensurepip' >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
    say "Installing python3-venv (needs sudo)"
    sudo apt-get install -y python3-venv
  fi
fi

# 3. Virtual environment + dependencies (playdirector first, without its dependencies: see requirements.txt)
if [ ! -x "$VENV/bin/python" ]; then
  say "Creating $VENV"
  "$PY" -m venv "$VENV"
fi
say "Installing dependencies (this can take a few minutes)"
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --no-deps playdirector==0.4.2
# pip warns that playdirector wants netifaces: expected, the script does not need it, so that warning is hidden.
LOG="$(mktemp)"
if ! "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check -r "$APP/requirements.txt" >"$LOG" 2>&1; then
  cat "$LOG"; rm -f "$LOG"; die "Installing the dependencies failed (see above)."
fi
grep -v -e "dependency resolver does not currently" -e "requires netifaces" -e '^$' "$LOG" || true
rm -f "$LOG"
"$VENV/bin/python" -c 'import sys; sys.path.insert(0, sys.argv[1]); import ps5_youtube' "$APP" \
  || die "The install finished but the script does not import. See the errors above."

chmod +x "$ROOT/start.sh" 2>/dev/null || true
cat <<EOF

$(say "Installed.")

Next:
  ./start.sh            start the web page, then open http://localhost:8731 and press Pair
  ./start.sh --lan      the same, but reachable from your phone or other devices on your network
  ./start.sh --pair     or pair from the terminal instead (any script option works, e.g. status, off, --help)
EOF
if [ "$OS" != "Linux" ]; then
  echo
  echo "Note: on macOS the PS5 can only be woken from rest mode (Bluetooth power-on from fully off is Linux only)."
fi
