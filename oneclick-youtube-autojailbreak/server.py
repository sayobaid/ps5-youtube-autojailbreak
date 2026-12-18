#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Web front end (Home Assistant ingress) for ps5_youtube.py.

It only runs the script: buttons start it, the page shows its output as a terminal would and a box sends the answers
to its questions. Every step and explanation of the pairing wizard is the script's own (python ps5_youtube.py --pair).
The script runs in a pseudo-terminal, so its prompts behave as in a real one (secrets are not echoed).

Home Assistant can also start a run without the page: the hassio.addon_stdin action with input "run" (or "always",
"rehearse", "status").
"""
from __future__ import annotations

import codecs
import json
import os
import pty
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8731"))
SCRIPT = HERE / "ps5_youtube.py"
MODES = {
    "pair": ["--pair"],
    "run": [],
    "off": ["off"],
    "always": ["--youtube", "always"],
    "rehearse": ["--rehearse"],
    "status": ["status"],
    "reference": ["reference"],
}
ENV = dict(
    os.environ,
    PS5_AUTO_YT_DIR=os.environ.get("PS5_AUTO_YT_DIR", "/config"),
    PS5_AUTO_YT_CMD="ps5_youtube.py",
    PS5_AUTO_YT_PAIR_HINT="Pair (on the add-on's page)",
    PS5_AUTO_YT_RUN_HINT="Run (on the add-on's page), or the hassio.addon_stdin action with input \"run\"",
    PYTHONUNBUFFERED="1",
)
# Ingress requests come from the Supervisor's proxy; with host networking the port is open on the host, so nothing
# else is served (127.0.0.1 for tests on the host itself). Without the Supervisor (e.g. a plain Docker/Home Assistant
# Container setup) the page is reached directly over the LAN: PS5_ALLOWED_IPS adds addresses, PS5_ALLOW_ALL=1 serves
# anyone who can reach the port (fine on a trusted home LAN; the page has no auth of its own).
ALLOWED = set(filter(None, os.environ.get("PS5_ALLOWED_IPS", "172.30.32.2,127.0.0.1").replace(" ", "").split(",")))
ALLOW_ALL = os.environ.get("PS5_ALLOW_ALL") == "1"
MAX_OUTPUT = 400_000

# What it leaves in Home Assistant once paired (homeassistant_api in config.yaml):
#  - script.<SCRIPT_ID>: a button for dashboards and an action for automations; it sends "run" to this add-on's stdin;
#  - sensor.<SCRIPT_ID>: the result of the last run (state ok / error / running; details as attributes);
#  - event <EVENT>: fired when a run ends, with the script's JSON, so an automation can wait for it.
SCRIPT_ID = "ps5_youtube_jailbreak"
SENSOR = f"sensor.{SCRIPT_ID}"
EVENT = f"{SCRIPT_ID}_finished"
# The Supervisor proxies the core API; without it (Home Assistant Container) point PS5_HA_API at the real core API
# (e.g. http://127.0.0.1:8123/api) and give PS5_HA_TOKEN a long-lived access token. PS5_MANAGE_SCRIPT=0 stops this
# process from creating the script entity (it would call hassio.addon_stdin, which needs the Supervisor): provide the
# script in YAML instead.
CORE_API = os.environ.get("PS5_HA_API", "http://supervisor/core/api")
MANAGE_SCRIPT = os.environ.get("PS5_MANAGE_SCRIPT", "1") != "0"
# The add-on's own slug, for the script's hassio.addon_stdin call: the container's hostname is the slug with dashes
# (local_oneclick_youtube_autojailbreak when installed as a local add-on; another prefix from a repository).
SLUG = socket.gethostname().replace("-", "_") if "oneclick" in socket.gethostname() else \
    "local_oneclick_youtube_autojailbreak"


def ha_api(method: str, path: str, body: dict | None = None) -> tuple[int, object]:
    """Home Assistant's REST API through the Supervisor (needs homeassistant_api: true)."""
    token = os.environ.get("PS5_HA_TOKEN") or os.environ.get("SUPERVISOR_TOKEN", "")
    if not token:   # the base image's s6 keeps the container's environment here (CMD does not get it)
        try:
            token = Path("/run/s6/container_environment/SUPERVISOR_TOKEN").read_text().strip()
        except OSError:
            pass
    if not token:
        return 0, "no SUPERVISOR_TOKEN (not running as a Home Assistant add-on)"
    req = urllib.request.Request(CORE_API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]
    except (OSError, ValueError) as e:
        return 0, str(e)


def paired() -> bool:
    try:
        cfg = json.loads((Path(ENV["PS5_AUTO_YT_DIR"]) / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(cfg.get("ip") and cfg.get("remoteplay") and cfg.get("reference"))


def console_status() -> dict:
    """A quick power-state check (DDP) for polling, independent of the interactive job: on / rest / off / unknown."""
    try:
        p = subprocess.run([sys.executable, str(SCRIPT), "status"], capture_output=True, text=True,
                           env=ENV, cwd=str(HERE), timeout=12)
        for line in reversed(p.stdout.splitlines()):
            if line.startswith("{"):
                return json.loads(line)
    except Exception as e:   # noqa: BLE001
        return {"ok": False, "state": "unknown", "error": f"{type(e).__name__}: {e}"}
    return {"ok": False, "state": "unknown", "error": "no status"}


JB_PORTS = (9021, 9120, 47989)   # payload loader, ps5upload, ProsperoSunshine: any answering = the jailbreak is loaded


def config_ip() -> str:
    try:
        cfg = json.loads((Path(ENV["PS5_AUTO_YT_DIR"]) / "config.json").read_text(encoding="utf-8"))
        return cfg.get("ip") or ""
    except (OSError, ValueError):
        return ""


def jailbreak_loaded(ip: str) -> bool:
    """Any of the jailbreak's ports answering on the console means its payloads are running."""
    if not ip:
        return False
    for port in JB_PORTS:
        try:
            with socket.create_connection((ip, port), timeout=0.6):
                return True
        except OSError:
            continue
    return False


def ensure_script() -> dict:
    """Creates (or fixes) script.<SCRIPT_ID> in Home Assistant. Only once paired: before that it could not work."""
    if not MANAGE_SCRIPT:   # provided in YAML (no Supervisor to run hassio.addon_stdin)
        return {"ok": True, "created": False, "error": ""}
    if not paired():
        return {"ok": False, "error": "not paired yet: run Pair first"}
    want = {
        "alias": "PS5: power on + YouTube jailbreak",
        "description": "Created by the oneclick-youtube-autojailbreak add-on: powers the PS5 on and, after a cold "
                       f"boot, opens YouTube (Y2JB). The result arrives in {SENSOR} and as the {EVENT} event.",
        "icon": "mdi:sony-playstation",
        "mode": "single",
        "sequence": [{"action": "hassio.addon_stdin", "data": {"addon": SLUG, "input": "run"}}],
    }
    code, current = ha_api("GET", f"/config/script/config/{SCRIPT_ID}")
    if code == 200 and isinstance(current, dict) and current.get("sequence") == want["sequence"]:
        return {"ok": True, "created": False}
    code, res = ha_api("POST", f"/config/script/config/{SCRIPT_ID}", want)
    if code != 200:
        return {"ok": False, "error": f"Home Assistant answered {code}: {res}"}
    print(f"created script.{SCRIPT_ID} in Home Assistant", flush=True)
    return {"ok": True, "created": True}


def report(mode: str, code: int | None, result: dict | None, started: float) -> None:
    """The sensor and the event for a run that ended (or "running" when it starts: code None)."""
    if mode not in ("run", "always", "rehearse"):   # the sensor is about jailbreak runs, not a status check
        return
    attrs = {"friendly_name": "PS5 AutoJB", "icon": "mdi:sony-playstation", "mode": mode,
             "started": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(started))}
    if code is None:
        state = "running"
    else:
        state = "ok" if code == 0 else "error"
        attrs.update({"finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "exit_code": code})
        if result:
            attrs.update({k: v for k, v in result.items() if isinstance(v, (str, int, float, bool, list, dict))})
    ha_api("POST", f"/states/{SENSOR}", {"state": state, "attributes": attrs})
    if code is not None:
        ha_api("POST", f"/events/{EVENT}", {"mode": mode, "ok": code == 0, "exit_code": code, "result": result or {}})


class Job:
    """One run of ps5_youtube.py at a time, in a pseudo-terminal."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.output = ""
        self.base = 0          # characters dropped from the front of output (it is capped)
        self.proc: subprocess.Popen | None = None
        self.fd = -1
        self.mode = ""
        self.exit: int | None = None
        self.started = 0.0
        self.run_start = 0

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, mode: str) -> str:
        with self.lock:
            if self.running():
                return f"already running ({self.mode}); stop it first"
            if mode not in MODES:
                return f"unknown mode {mode!r}"
            master, slave = pty.openpty()
            self.proc = subprocess.Popen([sys.executable, "-u", str(SCRIPT), *MODES[mode]], stdin=slave,
                                         stdout=slave, stderr=slave, env=ENV, cwd=str(HERE),
                                         start_new_session=True, close_fds=True)
            os.close(slave)
            self.fd, self.mode, self.exit, self.started = master, mode, None, time.time()
            self._append(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {mode}: ps5_youtube.py "
                         f"{' '.join(MODES[mode])} ===\n")
            self.run_start = self.base + len(self.output)
            threading.Thread(target=report, args=(mode, None, None, self.started), daemon=True).start()
            threading.Thread(target=self._read, args=(master, self.proc), daemon=True).start()
            return ""

    def _finished(self, mode: str, code: int, text: str, started: float) -> None:
        """After a run: its JSON result to the sensor and the event; after a good Pair, the Home Assistant script."""
        result = None
        for line in reversed(text.splitlines()):
            if line.startswith("{"):
                try:
                    result = json.loads(line)
                    break
                except ValueError:
                    pass
        report(mode, code, result, started)
        if mode == "pair" and code == 0:
            r = ensure_script()
            with self.lock:
                self._append(f"Home Assistant: script.{SCRIPT_ID} " + (
                    "is ready (a button and an action for automations; see the page)\n" if r.get("ok")
                    else f"could not be created: {r.get('error')}\n"))

    def _append(self, text: str) -> None:
        self.output += text
        if len(self.output) > MAX_OUTPUT:
            cut = len(self.output) - MAX_OUTPUT
            self.output = self.output[cut:]
            self.base += cut
        sys.stdout.write(text)   # the add-on's log too
        sys.stdout.flush()

    def _read(self, fd: int, proc: subprocess.Popen) -> None:
        dec = codecs.getincrementaldecoder("utf-8")("replace")
        while True:
            try:
                r, _, _ = select.select([fd], [], [], 0.5)
                if not r:
                    if proc.poll() is not None:
                        break
                    continue
                data = os.read(fd, 4096)
            except OSError:   # EIO: the child closed the terminal
                break
            if not data:
                break
            with self.lock:
                self._append(dec.decode(data).replace("\r\n", "\n").replace("\r", ""))
        code = proc.wait()
        with self.lock:
            self.exit = code
            run_text = self.output[max(self.run_start - self.base, 0):]
            mode, started = self.mode, self.started
            self._append(f"=== finished: exit code {code} ===\n")
            try:
                os.close(fd)
            except OSError:
                pass
            if self.fd == fd:
                self.fd = -1
        threading.Thread(target=self._finished, args=(mode, code, run_text, started), daemon=True).start()

    def send(self, text: str) -> str:
        with self.lock:
            if not self.running() or self.fd < 0:
                return "nothing is running"
            os.write(self.fd, (text + "\n").encode("utf-8"))
            return ""

    def stop(self) -> str:
        with self.lock:
            if not self.running():
                return "nothing is running"
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except OSError as e:
                return str(e)
            return ""

    def state(self, since: int) -> dict:
        with self.lock:
            start = max(since - self.base, 0)
            last_line = self.output.rsplit("\n", 1)[-1]
            return {"running": self.running(), "mode": self.mode, "exit": self.exit,
                    "text": self.output[start:], "next": self.base + len(self.output),
                    "secret": self.running() and "not shown" in last_line}


JOB = Job()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):   # quiet: the page polls twice a second
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _allowed(self) -> bool:
        if ALLOW_ALL or self.client_address[0] in ALLOWED:
            return True
        self._send(403, b"forbidden", "text/plain")
        return False

    def do_GET(self):
        if not self._allowed():
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path in ("/icon.png", "/favicon.ico"):   # the tile logo (dashboards read it from the page's <link>)
            try:
                self._send(200, (HERE / "icon.png").read_bytes(), "image/png")
            except OSError:
                self._send(404, b"not found", "text/plain")
        elif path == "/api/ha":
            code, st = ha_api("GET", f"/states/script.{SCRIPT_ID}")
            self._json(200, {"paired": paired(), "script": f"script.{SCRIPT_ID}", "script_exists": code == 200,
                             "sensor": SENSOR, "event": EVENT, "addon": SLUG,
                             "api": "" if code in (200, 404) else str(st)})
        elif path == "/api/status":   # live power state (on / rest / off) + jailbreak, for the page and HA
            st = console_status()
            st["jailbreak"] = jailbreak_loaded(config_ip()) if st.get("state") == "on" else False
            self._json(200, st)
        elif path == "/api/state":
            q = self.path.split("since=", 1)
            since = int(q[1].split("&")[0]) if len(q) > 1 and q[1].split("&")[0].isdigit() else 0
            self._json(200, JOB.state(since))
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if not self._allowed():
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            body = {}
        if self.path == "/api/start":
            err = JOB.start(str(body.get("mode", "")))
        elif self.path == "/api/input":
            err = JOB.send(str(body.get("text", "")))
        elif self.path == "/api/stop":
            err = JOB.stop()
        elif self.path == "/api/ha/script":
            r = ensure_script()
            err = "" if r.get("ok") else r.get("error", "failed")
        else:
            return self._send(404, b"not found", "text/plain")
        self._json(409 if err else 200, {"ok": not err, "error": err})


def read_stdin() -> None:
    """hassio.addon_stdin: one command per line ("run", "always", "rehearse", "status"), as a JSON string or bare."""
    for line in sys.stdin:
        cmd = line.strip()
        try:
            cmd = str(json.loads(cmd))
        except ValueError:
            pass
        cmd = cmd.strip().lower()
        if cmd in ("run", "off", "always", "rehearse", "status"):
            err = JOB.start(cmd)
            if err:
                print(f"stdin {cmd!r}: {err}", flush=True)
        elif cmd:
            print(f"stdin: unknown command {cmd!r} (use run, off, always, rehearse or status)", flush=True)


def main() -> None:
    threading.Thread(target=read_stdin, daemon=True).start()
    if paired():   # an add-on paired before this version (or a script deleted by hand) gets its script back
        threading.Thread(target=lambda: print(f"script.{SCRIPT_ID}: {ensure_script()}", flush=True),
                         daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"oneclick-youtube-autojailbreak: web page on port {PORT} (Home Assistant ingress)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
