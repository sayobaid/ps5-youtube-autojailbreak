#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""ps5-auto-yt-jailbreak: power on a PS5 and open YouTube (Y2JB) to load the jailbreak. One script, Python only.

    python ps5_youtube.py --pair              # once: console, controller over USB, Remote Play, YouTube (asks you)
    python ps5_youtube.py                     # power on and, after a cold boot, open YouTube (fails without --pair)
    python ps5_youtube.py --youtube always    # open it even if it was not off (only if the jailbreak does not answer)
    python ps5_youtube.py status              # on, rest mode or off (DDP), touching nothing

What a run with no arguments does:
1. Asks the console over DDP (UDP 9302) and pings it: 200 = on, 620 = rest mode, nothing = off.
2. If it is not on: on Linux, with the saved Bluetooth addresses and pywakepsx-on-bt, it pages the console like the PS
   button of a paired controller (works from fully off); otherwise, from rest mode, it wakes it over DDP (WAKEUP with
   the pairing key). Then it asks over DDP every 2 s until the console answers as on.
3. YouTube (--youtube auto): only if the console was fully off, because then it comes back without the jailbreak.
   First it checks the jailbreak's ports (--ports, 9021, 9120 and 47989 by default): if any answers, the jailbreak is
   already loaded and YouTube is not opened.
4. Opens a Remote Play session (playdirector, the pyremoteplay engine), holds PS to go home, switches to Media with R1
   and finds YouTube on the row by comparing each tile with the saved reference. It presses ✕ only with YouTube
   selected and confirmed on two pictures; when unsure it presses nothing and exits with an error.

The way the row is searched (positions, color grid, thresholds) comes from `rp` (its nav.inc), measured on a PS5 Pro
on 10.20 at 1920x1080 on 2026-11-11. One JSON line is printed at the end (stdout) and progress goes to stderr. Exit
code 0 when everything ended as asked, 1 when not, 2 for invalid arguments or missing setup.

The setup (pairing keys and the profile passcode) is kept in ~/.ps5-auto-yt-jailbreak/config.json, readable only by
the user (PS5_AUTO_YT_DIR changes the folder). See README.md.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import platform
import re
import socket
import subprocess
import sys
import time
import types
from pathlib import Path

DATA_DIR = Path(os.environ.get("PS5_AUTO_YT_DIR", Path.home() / ".ps5-auto-yt-jailbreak"))
CONFIG = DATA_DIR / "config.json"
DDP_PORT = 9302
DDP_SRCH = b"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n"
JAILBREAK_PORTS = "9021,9120,47989"   # payload loader, ps5upload, ProsperoSunshine
MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")
T0 = time.monotonic()
COMMAND = os.environ.get("PS5_AUTO_YT_CMD") or f"python {Path(sys.argv[0]).name}"   # how hints name this script
# How hints tell the user to pair and to run it (a front end, like the Home Assistant add-on, names its buttons here).
PAIR_HINT = os.environ.get("PS5_AUTO_YT_PAIR_HINT") or f"{COMMAND} --pair"
RUN_HINT = os.environ.get("PS5_AUTO_YT_RUN_HINT") or f"{COMMAND}   (no arguments)"

# The home row at 1920x1080 (rp, nav.inc): the selected tile stays put and the row slides under it.
# Slot 0 = selected (172,126, 168 px); 1 = the one to its left (x 49); 2.. = to its right, every 114 px from x 357.
ROW_SLOTS = 16
GRID, MARGIN = 10, 0.18        # 10x10 color grid of the tile's middle (18 % off each side)
MATCH, OTHER = 10.0, 20.0      # same title: 3.5-12 apart; other titles: 30 or more (measured on the Pro)
WIDTH, HEIGHT = 1920, 1080

PASSCODE_BUTTONS = {"left": "1", "←": "1", "up": "2", "↑": "2", "right": "3", "→": "3", "down": "4", "↓": "4",
                    "r1": "5", "r2": "6", "l1": "7", "l2": "8", "triangle": "9", "△": "9", "square": "0", "□": "0"}

GUIDE = """
How to pair: {pair}

Before you start:
  - YouTube must stay on the Media row of the home screen, where this script looks for it: highlight YouTube there,
    press OPTIONS and turn on "Keep on Home" (on some versions "Keep in Home"; in Spanish "Mantener en inicio").
    The Media row only shows the most recently used apps (14 at most, per Sony), so without it YouTube can drop off.
  - The console must be ON. If it is off, turn it on with the PS button of its controller.
  - The player profile you want to pair must be signed in and IN FRONT on the console.
  - Remote Play enabled for that profile: Settings > System > Remote Play > Enable Remote Play.
  - The console's IP address: Settings > System > Console Information (also under Settings > Network >
    Connection Status).

It asks, in this order:
  1. The console: it looks for it on the network (DDP), or you type its IP address.
  2. Bluetooth (Linux only, with a compatible adapter close to the console): plug a controller that is already paired
     with the console into this computer over USB; its address and its console's address are read from it. To use
     another controller, pair it with the console first: plug it into the console over USB and press PS.
  3. The Remote Play data, as rp add asks for it:
     - The profile's AccountId (where to find it: below).
     - The 8-digit PIN: Settings > System > Remote Play > Link Device. It expires in a few minutes, so open it when
       the script asks for it.
     - The profile's passcode, only if it has one: 4 digits, or the 4 buttons you press on the console's passcode
       screen. Press Enter if the profile has no passcode.
     A profile activated only offline can pair and still be rejected when connecting (0x80108b12).
  4. YouTube: the script walks the Media row and you tell it, watching the TV, when YouTube is selected.
Each step is saved as soon as it works; running --pair again offers to keep what is already saved.
"""

ACCOUNT_ID_HELP = """   The AccountId: 8 bytes, 12 base64 characters ending in '=' (or 0x + 16 hex). It is not the Online ID (the
   PSN name), and it must be the one of the profile in front. Where to find it:
     - With the jailbreak loaded: ps5upload (the PC app) > Accounts > Users lists each profile's AccountId.
       The ps5-remoteplay-get-pin payload shows it too.
     - With a PSN account (the profile signed in to PSN at some point): chiaki-ng's "PSN Login" button, or its
       scripts/psn-account-id.py (both sign in to Sony and print it in this format); or "Public Lookup" in
       chiaki-ng, or psn.flipscreen.games, with the Online ID.
     - A local profile never signed in to PSN has no AccountId until it is activated offline (OffAct, or
       ps5upload: Play > Set up); then use ps5upload as above.
     - Already paired with rp: it is the second column of that profile's line in rp's ~/.credentials."""


def run_async(coro):
    """asyncio.run, but with the selector event loop on Windows: with the IOCP loop (Windows' default) closing hung
    forever on a pending read of the session (measured with the Pro on 2026-11-12)."""
    factory = asyncio.SelectorEventLoop if os.name == "nt" else None
    with asyncio.Runner(loop_factory=factory) as runner:
        return runner.run(coro)


def step(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} +{time.monotonic() - T0:5.1f}s {text}", file=sys.stderr, flush=True)


def say(text: str = "") -> None:
    print(text, file=sys.stderr, flush=True)


# --- Setup file ----------------------------------------------------------------------------------------------------------

def load_config() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def save_config(cfg: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.name != "nt":
        os.chmod(tmp, 0o600)   # it holds the pairing keys and the profile passcode
    tmp.replace(CONFIG)


def missing_setup(cfg: dict, with_bluetooth: bool) -> list[str]:
    missing = []
    if not cfg.get("ip") or not cfg.get("remoteplay"):
        missing.append("Remote Play pairing")
    if not cfg.get("reference"):
        missing.append("YouTube reference")
    if with_bluetooth and not (cfg.get("bluetooth") or {}).get("controller"):
        missing.append("Bluetooth addresses")
    return missing


# --- Console state (standard library only) -------------------------------------------------------------------------------

def ddp(ip: str, timeout: float = 1.5) -> int | None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        try:
            s.sendto(DDP_SRCH, (ip, DDP_PORT))
            data, _ = s.recvfrom(4096)
        except OSError:
            return None
    try:
        return int(data.decode("utf-8", "replace").split()[1])
    except (IndexError, ValueError):
        return None


def ping(ip: str) -> bool:
    cmd = ["ping", "-n", "1", "-w", "1000", ip] if platform.system() == "Windows" else ["ping", "-c", "1", "-W", "1", ip]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def console_state(ip: str) -> dict:
    code = None
    for _ in range(2):  # UDP: one lost packet must not say "off"
        code = ddp(ip)
        if code is not None:
            break
    if code == 200:
        return {"state": "on"}
    if code == 620:
        return {"state": "rest"}
    alive = ping(ip)  # answers ping but not DDP: unknown
    return {"state": "unknown" if alive else "off", "ping": alive}


def open_ports(ip: str, ports: list[int]) -> list[int]:
    found = []
    for p in ports:
        try:
            with socket.create_connection((ip, p), timeout=1.0):
                found.append(p)
        except OSError:
            pass
    return found


def wait_on(ip: str, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if ddp(ip) == 200:
            return True
        time.sleep(2)
    return ddp(ip) == 200


def find_consoles(wait: float = 2.0) -> list[dict]:
    """Consoles that answer DDP on the local network (broadcast to 255.255.255.255:9302)."""
    seen: dict[str, dict] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.settimeout(0.3)
        try:
            s.sendto(DDP_SRCH, ("255.255.255.255", DDP_PORT))
        except OSError:
            return []
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                data, addr = s.recvfrom(4096)
            except OSError:
                continue
            lines = data.decode("utf-8", "replace").splitlines()
            fields = dict(line.split(":", 1) for line in lines[1:] if ":" in line)
            try:
                code = int(lines[0].split()[1])
            except (IndexError, ValueError):
                continue
            seen[addr[0]] = {"ip": addr[0], "name": fields.get("host-name", ""), "type": fields.get("host-type", ""),
                             "state": {200: "on", 620: "rest mode"}.get(code, str(code))}
    return list(seen.values())


# --- Bluetooth (pywakepsx-on-bt, Linux only) -----------------------------------------------------------------------------

def bluetooth_unavailable(cfg: dict) -> str:
    """'' when this computer can page the console over Bluetooth; otherwise why not."""
    bt = cfg.get("bluetooth") or {}
    if not bt.get("controller") or not bt.get("console"):
        return "no Bluetooth addresses saved (run --pair)"
    if platform.system() != "Linux":
        return "Bluetooth power-on only works on Linux"
    try:
        import pywakepsx_on_bt  # noqa: F401
    except ImportError:
        return "pywakepsx-on-bt is not installed (pip install pywakepsx-on-bt)"
    return ""


def bluetooth_power_on(cfg: dict, wait: float = 6.0) -> dict:
    from pywakepsx_on_bt import detect_strategy, wake_psx
    from pywakepsx_on_bt.strategies._hci_io import read_bd_addr

    bt = cfg["bluetooth"]
    adapter = bt.get("adapter", "hci0")
    idx = int(adapter[3:])
    before = read_bd_addr(idx)
    strategy = detect_strategy(idx)
    t = time.monotonic()
    r = wake_psx(bt["controller"], bt["console"], adapter=adapter, timeout=wait, spoof_strategy=strategy)
    out = {"ok": r.outcome == "success", "outcome": r.outcome, "hci": f"0x{r.status_code:02X} {r.status_text}",
           "seconds": round(time.monotonic() - t, 2)}
    try:
        out["address_restored"] = read_bd_addr(idx) == before
    except Exception as e:  # noqa: BLE001
        out["address_restored"] = f"{type(e).__name__}: {e}"
    return out


def bluetooth_name(console: str, adapter: str, wait: float = 6.0) -> dict:
    """HCI Remote Name Request to the console's address, with the adapter's own address (nothing spoofed): when on, it
    answers with its name ("PlayStation 5"); 0x04 = nobody answered (too far, or a wrong address)."""
    import struct

    from pywakepsx_on_bt.mac import mac_to_bytes, normalize_mac
    from pywakepsx_on_bt.strategies._hci_io import open_hci_socket

    addr = mac_to_bytes(normalize_mac(console), little_endian=True)
    cmd = struct.pack("<BHB", 0x01, 0x0419, 10) + addr + bytes([0x01, 0x00, 0x00, 0x00])
    t0 = time.monotonic()
    with open_hci_socket(int(adapter[3:]), wait + 5) as sock:
        sock.send(cmd)
        while True:
            try:
                data = sock.recv(512)
            except (TimeoutError, socket.timeout):
                return {"ok": False, "outcome": "no answer"}
            if len(data) < 4 or data[0] != 0x04:
                continue
            if data[1] == 0x0F and struct.unpack_from("<H", data, 5)[0] == 0x0419 and data[3] != 0:
                return {"ok": False, "outcome": f"command rejected 0x{data[3]:02X}"}
            if data[1] == 0x07 and data[4:10] == addr:
                return {"ok": data[3] == 0, "hci": f"0x{data[3]:02X}",
                        "name": data[10:].split(b"\0", 1)[0].decode("utf-8", "replace"),
                        "seconds": round(time.monotonic() - t0, 2)}


# --- Remote Play (playdirector / pyremoteplay) ----------------------------------------------------------------------------

def load_remoteplay():
    """Imports the Remote Play engine. netifaces (only used to search the network for consoles) does not install on
    Windows with Python 3.12+; this script always uses the IP address, so an empty stand-in is enough if it is missing."""
    try:
        import netifaces  # noqa: F401
    except ImportError:
        stub = types.ModuleType("netifaces")
        stub.AF_INET = socket.AF_INET
        stub.interfaces = lambda: []
        stub.ifaddresses = lambda _iface: {}
        sys.modules["netifaces"] = stub
    try:
        from pyremoteplay import RPDevice
        from pyremoteplay.profile import Profiles
        from pyremoteplay.receiver import AVReceiver
        from pyremoteplay.session import Session
    except ImportError as e:
        raise SystemExit(f"the Remote Play engine is missing ({e}): see README.md, Install") from e
    _patch_passcode(Session)
    return RPDevice, Profiles, AVReceiver


def _patch_passcode(Session) -> None:
    """pyremoteplay defines LOGIN_PIN_REQUEST but never answers it: a profile with a passcode waits forever. As in
    chiaki-ng (lib/src/ctrl.c): the request (type 0x04) is answered with type 0x8004 and the passcode as ASCII digits,
    encrypted with the local counter. The login result (type 0x05) is logged too."""
    if getattr(Session, "_ps5yt_patched", False):
        return
    original = Session._handle

    def _handle(self, data: bytes):
        kind = int.from_bytes(data[4:6], "big") if len(data) >= 6 else -1
        if kind == 0x04:
            code = getattr(self, "_ps5yt_passcode", "")
            if code and not getattr(self, "_ps5yt_passcode_sent", False):
                self._ps5yt_passcode_sent = True
                step("the console asks for the profile passcode: sending the saved one")
                enc = self._cipher.encrypt(code.encode("ascii"))
                self._send(len(enc).to_bytes(4, "big") + (0x8004).to_bytes(2, "big") + b"\0\0" + enc)
            else:
                self.error = "the console asks for the profile passcode and none is saved (or it was not accepted)"
                step(self.error)
            return None
        if kind == 0x05:
            step("the console answered the login")
        return original(self, data)

    Session._handle = _handle
    Session._ps5yt_patched = True


def signature(img, x: int, y: int, w: int, h: int) -> list[float]:
    """Mean color of a 10x10 grid over the middle of the box (as rp's row_sig)."""
    x0, y0 = x + w * MARGIN, y + h * MARGIN
    cw, ch = w * (1 - 2 * MARGIN) / GRID, h * (1 - 2 * MARGIN) / GRID
    out = []
    for gy in range(GRID):
        for gx in range(GRID):
            ax, ay = int(x0 + gx * cw), int(y0 + gy * ch)
            bx, by = int(x0 + (gx + 1) * cw), int(y0 + (gy + 1) * ch)
            cell = img[ay:by, ax:bx].reshape(-1, 3)
            out.extend(float(v) for v in cell.mean(axis=0))
    return out


def distance(a: list[float], b: list[float]) -> float:
    return sum(abs(p - q) for p, q in zip(a, b)) / len(a)


def slot(k: int) -> tuple[int, int, int]:
    if k == 0:
        return 172, 126, 168
    return (49 if k == 1 else 357 + (k - 2) * 114), 127, 106


def row_signatures(img) -> list[list[float]]:
    out = []
    for k in range(ROW_SLOTS):
        x, y, s = slot(k)
        if x + s <= WIDTH:
            out.append(signature(img, x, y, s, s))
    return out


def find_youtube(sigs: list[list[float]], ref: dict) -> tuple[int, list[float]]:
    """The row slot holding YouTube (or -1): 10 or less from its reference and 20 or more from every other tile seen
    during setup. If two slots qualify there is no certainty: -1."""
    yt = [ref["youtube"]] + ([ref["youtube_selected"]] if ref.get("youtube_selected") else [])
    others = ref.get("others", [])
    dists, hits = [], []
    for k, f in enumerate(sigs):
        d = min(distance(f, r) for r in yt)
        o = min((distance(f, r) for r in others), default=1e9)
        dists.append(round(d, 1))
        if d <= MATCH and o >= OTHER:
            hits.append(k)
    return (hits[0] if len(hits) == 1 else -1), dists


class SessionLost(RuntimeError):
    """The console closed the Remote Play session (or its video stopped)."""


class Screen:
    """The Remote Play session: the latest video frame (as a 1920x1080 RGB array) and the buttons."""

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.device = None
        self.latest = None
        self.latest_t = 0.0   # when the latest frame arrived (monotonic)

    def alive(self) -> bool:
        """The session is up and video keeps coming (the console sends frames all the time, even on a still screen)."""
        d = self.device
        return bool(d is not None and d.session is not None and not d.session.is_stopped
                    and self.latest is not None and time.monotonic() - self.latest_t < 5)

    async def connect(self, timeout: float) -> None:
        RPDevice, Profiles, AVReceiver = load_remoteplay()
        screen = self

        class LatestFrame(AVReceiver):
            def handle_video(self, frame):
                screen.latest = frame
                screen.latest_t = time.monotonic()

            def handle_audio(self, frame):
                pass

        rp = self.cfg["remoteplay"]
        end = time.monotonic() + timeout
        error = ""
        while time.monotonic() < end:
            self.device = RPDevice(self.cfg["ip"])
            status = await self.device.async_get_status() or {}
            if status.get("status-code") != 200:
                error = "the console does not answer as on over DDP"
                step(f"Remote Play: {error}; retrying in 3 s")
                await asyncio.sleep(3)
                continue
            user = rp["profiles"][rp["user"]]
            if not user.get("hosts") and rp.get("keys") and status.get("host-id"):
                # A pairing imported from rp goes under the host-id the console reports (DDP), as pyremoteplay keeps it.
                user["hosts"] = {status["host-id"]: {"type": status.get("host-type", "PS5"), "data": rp.pop("keys")}}
                save_config(self.cfg)
            session = self.device.create_session(rp["user"], profiles=Profiles(rp["profiles"]),
                                                 receiver=LatestFrame(), resolution=self.cfg.get("resolution", "1080p"),
                                                 fps="low")
            if session is None:
                raise RuntimeError("the saved pairing does not match this console (run --pair again)")
            session._ps5yt_passcode = rp.get("passcode", "")
            try:
                if await asyncio.wait_for(self.device.connect(), 25) and \
                        await self.device.async_wait_for_session(timeout=20):
                    self.device.controller.start()
                    for _ in range(50):   # the first frame comes after the network test
                        if self.latest is not None:
                            step("Remote Play session ready")
                            return
                        await asyncio.sleep(0.2)
                    error = "the session brings no video"
                else:
                    error = session.error or "the console did not accept the session"
            except asyncio.TimeoutError:
                error = "the console did not answer in time"
            self.close()
            if "passcode" in error:
                break
            step(f"Remote Play: {error}; retrying in 3 s")
            await asyncio.sleep(3)
        raise RuntimeError(f"Remote Play: {error}")

    def close(self) -> None:
        if self.device is not None:
            try:
                self.device.disconnect()
            except Exception:  # noqa: BLE001
                pass
        self.device, self.latest = None, None

    def grab(self):
        frame = self.latest
        if frame is None or not self.alive():
            raise SessionLost("the Remote Play session was lost")
        if frame.width != WIDTH or frame.height != HEIGHT:
            frame = frame.reformat(width=WIDTH, height=HEIGHT)
        return frame.to_ndarray(format="rgb24")

    async def grab_still(self):
        """Two frames in a row that are almost the same over the row's band (the row stopped sliding)."""
        img = self.grab()
        for _ in range(6):
            await asyncio.sleep(0.15)
            new = self.grab()
            same = distance(signature(img, 0, 120, WIDTH, 180), signature(new, 0, 120, WIDTH, 180)) < 2.0
            img = new
            if same:
                break
        return img

    async def press(self, name: str, times: int = 1, hold: float = 0.1, gap: float = 0.12) -> None:
        if not self.alive():
            raise SessionLost("the Remote Play session was lost")
        for i in range(times):
            await self.device.controller.async_button(name, "press")
            await asyncio.sleep(hold)
            await self.device.controller.async_button(name, "release")
            if i + 1 < times:
                await asyncio.sleep(gap)

    async def home_media(self, attempt: int) -> None:
        """Home from wherever it is (PS held 650 ms: the long press starts at 450 ms on 10.20) and the Media tab with
        R1 (three quick ones while home draws; on its own tab R1 changes nothing)."""
        if attempt:
            await self.press("CIRCLE")    # close whatever is on top
            await asyncio.sleep(0.6)
        await self.press("PS", hold=0.65)
        await self.press("R1", times=3, hold=0.04, gap=0.04)
        await asyncio.sleep(1.5)
        await self.press("R1")
        await asyncio.sleep(0.6)


async def open_youtube(cfg: dict, timeout: float, press_cross: bool = True) -> dict:
    ref = cfg.get("reference")
    if not ref:
        return {"opened": False, "error": "no YouTube reference (run --pair)"}
    s = Screen(cfg)
    try:
        await s.connect(timeout)
        for attempt in range(3):
            if not s.alive():
                step("the Remote Play session was lost: opening a new one")
                s.close()
                await s.connect(timeout)
            try:
                result = await _find_and_open(s, ref, attempt, press_cross)
            except SessionLost:
                continue
            if result is not None:
                return result
        return {"opened": False, "error": "could not find YouTube on the Media row with certainty (✕ not pressed). "
                "Is YouTube kept on the home screen (OPTIONS on it > Keep on Home)?"}
    except Exception as e:  # noqa: BLE001
        return {"opened": False, "error": f"{e}"}
    finally:
        s.close()


async def _find_and_open(s: Screen, ref: dict, attempt: int, press_cross: bool) -> dict | None:
    """One attempt: home, Media, find YouTube, move to it, confirm it and press ✕. None = not found this time.
    A lost session before ✕ raises SessionLost (the caller reconnects and tries again); after ✕ nothing is retried,
    so YouTube is never launched twice."""
    await s.home_media(attempt)
    k, dists = find_youtube(row_signatures(await s.grab_still()), ref)
    step(f"row (distance to YouTube per slot): {dists[:8]}")
    if k < 0:
        # Only one tile shows to the left of the selection: if YouTube is further left, go to the start of the row
        # (plenty of ←; on the first tile it does nothing) and look again, as rp does.
        step("not in view: going to the start of the row")
        await s.press("LEFT", times=20, hold=0.06, gap=0.06)
        await asyncio.sleep(0.6)
        k, dists = find_youtube(row_signatures(await s.grab_still()), ref)
        step(f"row from the start: {dists[:8]}")
    if k < 0:
        return None
    for _ in range(3):
        if k == 0:
            break
        await s.press("LEFT" if k == 1 else "RIGHT", times=1 if k == 1 else k - 1)
        await asyncio.sleep(0.5)
        k, dists = find_youtube(row_signatures(await s.grab_still()), ref)
        step(f"after moving: {dists[:8]}")
    if k != 0:
        return None
    # Selected: a second picture confirms it before ✕.
    await asyncio.sleep(0.2)
    k2, _ = find_youtube(row_signatures(await s.grab_still()), ref)
    if k2 != 0:
        return None
    if not press_cross:
        step("YouTube selected (by picture, twice); rehearsal: not pressing ✕")
        return {"opened": False, "rehearsal": True, "selected": True, "attempt": attempt + 1}
    step("YouTube selected (by picture, twice): ✕")
    await s.press("CROSS")
    try:
        for _ in range(25):       # the row goes away once the app opens
            await asyncio.sleep(0.2)
            k3, _ = find_youtube(row_signatures(s.grab()), ref)
            if k3 != 0:
                return {"opened": True, "attempt": attempt + 1}
    except SessionLost:
        return {"opened": True, "confirmed_on_screen": False, "attempt": attempt + 1,
                "note": "✕ pressed on YouTube; the session closed right after, so the change was not seen"}
    return {"opened": False, "error": "pressed ✕ on YouTube, but the screen did not change in 5 s"}


# --- Interactive pairing (--pair) -----------------------------------------------------------------------------------------

def ask(text: str, secret: bool = False) -> str:
    import getpass

    try:
        return (getpass.getpass(text) if secret else input(text)).strip()
    except EOFError as e:
        raise ValueError("cancelled: nobody to ask (run --pair in a terminal)") from e


def account_id_b64(text: str) -> str:
    """AccountId in base64 (12 characters) or 0x + 16 hex (as rp: the 8 bytes little-endian)."""
    import base64
    import binascii

    t = text.strip()
    msg = "the AccountId is 8 bytes: 12 base64 characters (ending in '=') or 0x + 16 hex"
    try:
        raw = int(t, 16).to_bytes(8, "little") if t.lower().startswith("0x") and len(t) == 18 else \
            base64.b64decode(t, validate=True)
    except (ValueError, binascii.Error) as e:
        raise ValueError(msg) from e
    if len(raw) != 8:
        raise ValueError(msg)
    return base64.b64encode(raw).decode()


def passcode_digits(text: str) -> str:
    """4 digits, or 4 buttons as pressed on the console's passcode screen (up up r1 square, ↑ ↑ R1 □)."""
    t = text.strip()
    if re.fullmatch(r"\d{4}", t):
        return t
    for g in "←↑→↓△□":
        t = t.replace(g, f" {g} ")
    parts = t.lower().split()
    if len(parts) == 4 and all(p in PASSCODE_BUTTONS for p in parts):
        return "".join(PASSCODE_BUTTONS[p] for p in parts)
    raise ValueError("the passcode is 4 digits, or 4 of these buttons: left, up, right, down, l1, l2, r1, r2, "
                     "triangle, square")


def _pair_console(w: dict) -> None:
    say("\n1) The console (it must be ON, with the profile to pair in front)")
    seen = [c for c in find_consoles() if c["type"].upper().startswith("PS")]
    for i, c in enumerate(seen, 1):
        say(f"   {i}. {c['name'] or 'PS5'} at {c['ip']} ({c['state']})")
    current = w.get("ip", "")
    default = seen[0]["ip"] if len(seen) == 1 else current
    if not seen:
        say("   No console answered the network search (it is off, or on another network; its IP may still work).")
        say("   Its IP address is in Settings > System > Console Information (or Settings > Network > Connection "
            "Status).")
    r = ask(f"   Console IP address{', or its number above' if seen else ''}"
            f"{f' [Enter = {default}]' if default else ''}: ")
    if not r:
        r = default
    elif r.isdigit() and 1 <= int(r) <= len(seen):
        r = seen[int(r) - 1]["ip"]
    if not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", r or ""):
        raise ValueError(f"invalid IP address: {r!r}")
    w["ip"] = r
    state = console_state(r)["state"]
    say(f"   {r}: {state}")
    if state != "on":
        raise ValueError("the console must be ON for pairing: turn it on with the PS button of its controller, put "
                         f"the profile to pair in front and run {PAIR_HINT} again")


def _pair_bluetooth(w: dict, adapter: str) -> None:
    say("\n2) Bluetooth (to power the console on when it is fully off)")
    bt = w.get("bluetooth") or {}
    if bt.get("controller"):
        r = ask(f"   Saved: controller {bt['controller']}, console {bt['console']}. Enter = keep them, "
                "r = read a controller again: ").lower()
        if not r.startswith("r"):
            return
    if platform.system() != "Linux":
        say("   This computer is not Linux: it cannot power the console on over Bluetooth (rest mode still works). "
            "Skipping.")
        w["bluetooth"] = {}
        return
    try:
        from pywakepsx_on_bt import extract_psx_bt_macs
    except ImportError:
        say("   pywakepsx-on-bt is not installed (pip install pywakepsx-on-bt pyusb). Skipping.")
        w["bluetooth"] = {}
        return
    while True:
        r = ask("   Plug a controller that is already paired with the console into this computer over USB, then press "
                "Enter (s = skip this step): ")
        if r.lower().startswith("s"):
            say("   No Bluetooth: it will only power on from rest mode.")
            w["bluetooth"] = {}
            return
        try:
            found = extract_psx_bt_macs()
        except Exception as e:  # noqa: BLE001
            say(f"   Could not read USB: {type(e).__name__}: {e}")
            continue
        if not found:
            say("   No Sony controller on USB (a data cable? permission on /dev/bus/usb? libusb installed?). Again.")
            continue
        c = found[0]
        controller, console = c.get("dsx_mac", "").upper(), c.get("psx_mac", "").upper()
        say(f"   {c.get('controller_type', 'controller')}: its address {controller}; its last console {console}")
        if not (MAC_RE.match(controller) and MAC_RE.match(console)) or console == "00:00:00:00:00:00":
            say("   That controller has no console saved: pair it with the console first (USB to the console, then "
                "PS).")
            continue
        break
    w["bluetooth"] = {"controller": controller, "console": console, "adapter": adapter}
    say("   You can unplug it (press PS if it then stops working with the console). Checking that the console "
        "answers at that address…")
    try:
        r = bluetooth_name(console, adapter)
        if r.get("ok"):
            say(f"   It answered \"{r.get('name')}\" in {r.get('seconds')} s.")
        else:
            say(f"   No answer ({r.get('hci') or r.get('outcome')}): either the adapter is too far, or the controller "
                "was last paired with another console. Saving it anyway.")
    except Exception as e:  # noqa: BLE001
        say(f"   Could not check it ({type(e).__name__}: {e}). Saving it anyway.")


def _pair_remoteplay(w: dict) -> None:
    say("\n3) Remote Play, as rp add asks for it (the profile to pair must be in front on the console)")
    rp = w.get("remoteplay") or {}
    if rp.get("user") and rp.get("ip") == w["ip"]:
        r = ask(f"   Saved: a pairing for {rp['user']} with this console. Enter = keep it, p = pair again: ").lower()
        if not r.startswith("p"):
            return
    load_remoteplay()
    from playdirector import pair_console

    name = ask("   A name for this profile (only used here, e.g. its name on the console): ") or "profile"
    if not re.fullmatch(r"[\w.-]{1,63}", name):
        raise ValueError("the name takes letters, digits, '-', '_' or '.', no spaces")
    say(ACCOUNT_ID_HELP)
    account = account_id_b64(ask("   AccountId (base64, or 0x + 16 hex; not shown): ", secret=True))
    say("   Now on the console: Settings > System > Remote Play > Link Device. It shows an 8-digit PIN.")
    pin = re.sub(r"[\s-]", "", ask("   8-digit PIN (not shown): ", secret=True))
    if not re.fullmatch(r"\d{8}", pin):
        raise ValueError("the PIN is 8 digits")
    step(f"pairing {name} with {w['ip']}")
    try:
        cred = run_async(pair_console(w["ip"], account, pin, user=name))
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"pairing failed ({e}). Check the PIN (it expires in a few minutes), that the profile is in "
                         "front on the console and that the AccountId is that profile's") from e
    say("   Profile passcode, only if the profile has one: 4 digits, or the 4 buttons you press on the console's")
    say("   passcode screen, from this list:")
    say("     up, down, left, right (D-pad), l1, l2, r1, r2, triangle, square   (e.g.: up up r1 square)")
    say("   Cross and circle are not passcode buttons. Press Enter if the profile has no passcode.")
    code = ""
    while True:
        r = ask("   Passcode (Enter = none): ")
        if not r:
            break
        try:
            code = passcode_digits(r)
            break
        except ValueError as e:
            say(f"   {e}")
    w["remoteplay"] = {"user": cred["user"], "profiles": cred["profiles"], "host_id": cred.get("host_id", ""),
                       "passcode": code, "ip": w["ip"]}
    w.pop("reference", None)   # a new pairing may be another profile, with another Media row
    save_config(w)             # a working pairing is never lost, even if a later step fails
    say("   Paired (saved).")


async def _pair_reference(w: dict) -> None:
    say("\n4) YouTube: watch the TV. Take your time: the session stays open while you look.")
    if w.get("reference"):
        r = (await asyncio.to_thread(ask, "   Saved: a YouTube reference. Enter = keep it, r = redo it: ")).lower()
        if not r.startswith("r"):
            return
    s = Screen(w)
    seen: list[list[float]] = []   # the tiles already answered "no", in order from the start of the row

    async def at_tile() -> None:
        """A live session with the selection on tile len(seen) of the row; reconnects and walks back if it was lost."""
        if s.alive():
            return
        if s.device is not None:
            step("the Remote Play session was lost: opening a new one and going back to the same tile")
        s.close()
        await s.connect(60)
        await s.home_media(0)
        await s.press("LEFT", times=20, hold=0.06, gap=0.06)   # to the start of the row
        await asyncio.sleep(0.6)
        if seen:
            await s.press("RIGHT", times=len(seen), hold=0.06, gap=0.15)
            await asyncio.sleep(0.6)

    async def ask_live(text: str) -> str:
        # In a thread: while the user reads and answers, the event loop keeps the session alive (heartbeats, video).
        return (await asyncio.to_thread(ask, text)).lower()

    try:
        for _ in range(40):
            for tries in range(3):
                try:
                    await at_tile()
                    sigs = row_signatures(await s.grab_still())
                    break
                except SessionLost:
                    if tries == 2:
                        raise
            r = await ask_live("   Is the selected tile on the TV YouTube? (Enter = no, next one; y = yes; "
                               "q = cancel): ")
            if r.startswith("q"):
                raise ValueError("cancelled")
            if not r.startswith(("y", "s")):
                seen.append(sigs[0])
                try:
                    await at_tile()   # the answer may have taken long: if the session dropped, back to the same tile
                    await s.press("RIGHT")
                    await asyncio.sleep(0.5)
                except SessionLost:
                    pass   # the next at_tile() reconnects and walks to the next tile (len(seen) already counts it)
                continue
            # Selected it shows big; one step right it shows small, to the left of the selection (slot 1).
            for tries in range(3):
                try:
                    await at_tile()
                    sigs = row_signatures(await s.grab_still())
                    await s.press("RIGHT")
                    await asyncio.sleep(0.6)
                    sigs2 = row_signatures(await s.grab_still())
                    await s.press("LEFT")   # leave it selected, as it was
                    break
                except SessionLost:
                    if tries == 2:
                        raise
            yt_selected, yt = sigs[0], sigs2[1]
            others = seen + sigs[1:] + [sigs2[0]] + sigs2[2:]
            closest = min(min(distance(yt_selected, o), distance(yt, o)) for o in others)
            if closest < OTHER:
                raise ValueError(f"another tile looks too much like YouTube ({closest:.1f} < {OTHER}): no certainty")
            w["reference"] = {"youtube": yt, "youtube_selected": yt_selected, "others": others,
                              "selected_vs_small": round(distance(yt, yt_selected), 1)}
            say(f"   Saved (YouTube big vs small: {w['reference']['selected_vs_small']}; closest other tile: "
                f"{closest:.1f}).")
            return
        raise ValueError("went through 40 tiles without being told which one is YouTube")
    finally:
        s.close()


def cmd_pair(args, cfg: dict) -> dict:
    say(GUIDE.replace("{pair}", PAIR_HINT))
    w = cfg   # saved after every step: running --pair again offers to keep what already works
    _pair_console(w)
    save_config(w)
    _pair_bluetooth(w, args.adapter)
    save_config(w)
    _pair_remoteplay(w)
    save_config(w)
    run_async(_pair_reference(w))
    save_config(w)
    say(f"\nDone: saved in {CONFIG}.")
    say("\n\n"
        "   To test it: power the console off completely (not rest mode), then run:\n\n"
        f"       {RUN_HINT}\n\n"
        "   It powers the console on, opens YouTube and waits until the jailbreak is loaded.\n\n")
    return {"ok": True, "console": w["ip"], "bluetooth": bool(w.get("bluetooth")), "config": str(CONFIG)}


# --- Other commands -------------------------------------------------------------------------------------------------------

def cmd_reference(args, cfg: dict) -> dict:
    """Redo only step 4 of --pair; or, with --from-image and --slot, build it from a saved 1920x1080 picture."""
    if args.from_image:
        import numpy as np
        from PIL import Image, ImageDraw

        img = np.asarray(Image.open(args.from_image).convert("RGB").resize((WIDTH, HEIGHT)))
        if args.slot is None:
            im = Image.fromarray(img)
            d = ImageDraw.Draw(im)
            for k in range(ROW_SLOTS):
                x, y, s = slot(k)
                if x + s > WIDTH:
                    break
                d.rectangle([x, y, x + s, y + s], outline=(255, 0, 0), width=3)
                d.text((x + 8, y + s + 10), str(k), fill=(255, 255, 255))
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            im.save(DATA_DIR / "row.png")
            return {"ok": True, "row": str(DATA_DIR / "row.png"), "next": "run again with --slot N"}
        sigs = row_signatures(img)
        if not 0 <= args.slot < len(sigs):
            raise ValueError(f"slot {args.slot} is off the row (0-{len(sigs) - 1})")
        others = [f for i, f in enumerate(sigs) if i != args.slot]
        closest = min((distance(sigs[args.slot], o) for o in others), default=1e9)
        if closest < OTHER:
            raise ValueError(f"another tile looks too much like that one ({closest:.1f} < {OTHER}): no certainty")
        cfg["reference"] = {"youtube": sigs[args.slot], "others": others}
        save_config(cfg)
        return {"ok": True, "closest": round(closest, 1)}
    if not cfg.get("remoteplay"):
        raise ValueError(f"not paired: run {PAIR_HINT}")
    cfg.pop("reference", None)
    run_async(_pair_reference(cfg))
    save_config(cfg)
    return {"ok": True}


def cmd_import_rp(args, cfg: dict) -> dict:
    """Uses a profile already paired with `rp` (its ~/.credentials file) instead of pairing again. Reads only that
    profile's line and shows nothing of it. Format (rp's creds.h):
    <profile> <AccountId base64> <RegistKey hex, 16 bytes zero padded> <RP-Key hex> [<passcode>]"""
    path = Path(os.environ.get("RP_CREDENTIALS", Path.home() / ".credentials"))
    fields = None
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if parts and not parts[0].startswith("#") and parts[0] == args.profile:
            fields = parts
    if not fields or len(fields) < 4:
        raise ValueError(f"{path} has no paired profile {args.profile!r}")
    ip = args.ip
    conf = Path.home() / ".rp.conf"
    if not ip and conf.exists():
        for line in conf.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("host="):
                ip = line.split("=", 1)[1].strip()
    if not ip:
        raise ValueError("--ip is missing (and rp has none in ~/.rp.conf)")
    regist = bytes.fromhex(fields[2]).rstrip(b"\0").hex()   # pyremoteplay keeps it without the padding
    cfg["ip"] = ip
    cfg["remoteplay"] = {"user": args.profile, "profiles": {args.profile: {"id": fields[1], "hosts": {}}},
                         "keys": {"RegistKey": regist, "RP-Key": fields[3]},
                         "passcode": fields[4] if len(fields) > 4 else ""}
    save_config(cfg)
    return {"ok": True, "profile": args.profile, "with_passcode": len(fields) > 4, "config": str(CONFIG)}


def cmd_capture(args, cfg: dict) -> dict:
    """Connects, saves what is on screen (capture.png) and, with --media, goes home to the Media tab and saves that too
    (media.png). Never presses ✕. To test the session."""
    if not cfg.get("remoteplay"):
        raise ValueError(f"not paired: run {PAIR_HINT}")
    from PIL import Image

    async def go() -> dict:
        s = Screen(cfg)
        try:
            t = time.monotonic()
            await s.connect(60)
            out = {"ok": True, "connect_s": round(time.monotonic() - t, 1),
                   "video": f"{s.latest.width}x{s.latest.height}"}
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            Image.fromarray(s.grab()).save(DATA_DIR / "capture.png")
            out["capture"] = str(DATA_DIR / "capture.png")
            if args.media:
                await s.home_media(0)
                img = await s.grab_still()
                Image.fromarray(img).save(DATA_DIR / "media.png")
                out["media"] = str(DATA_DIR / "media.png")
                if cfg.get("reference"):
                    out["youtube_slot"], out["distances"] = find_youtube(row_signatures(img), cfg["reference"])
            return out
        finally:
            s.close()

    return run_async(go())


def cmd_run(args, cfg: dict) -> dict:
    ip = cfg.get("ip") or args.ip
    if not ip:
        raise ValueError(f"no console IP address: run {PAIR_HINT}")
    out: dict = {}
    if args.rehearse:
        # The whole way to YouTube selected, without powering anything on or pressing ✕ (fine with the jailbreak loaded).
        out["youtube"] = run_async(open_youtube(cfg, args.youtube_timeout, press_cross=False))
        out["ok"] = bool(out["youtube"].get("selected"))
        return out
    before = "not asked" if args.force else console_state(ip)["state"]
    out["before"] = before
    step(f"the console is {before}")
    if before != "on":
        why_not_bt = bluetooth_unavailable(cfg)
        if args.dry_run:
            out["would"] = "Bluetooth" if not why_not_bt else ("DDP WAKEUP" if before == "rest" else
                                                               f"nothing ({why_not_bt})")
        elif not why_not_bt:
            step("paging the console over Bluetooth, as its controller")
            try:
                out["bluetooth"] = bluetooth_power_on(cfg)
            except Exception as e:  # noqa: BLE001
                out["bluetooth"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            step(f"Bluetooth: {out['bluetooth'].get('hci') or out['bluetooth'].get('error')}")
        elif before == "rest" and cfg.get("remoteplay"):
            # DDP WAKEUP with the pairing key: only from rest mode (a console that is off does not answer DDP).
            step("rest mode: waking it over DDP")
            RPDevice, Profiles, _ = load_remoteplay()
            rp = cfg["remoteplay"]
            dev = RPDevice(ip)
            dev.get_status()
            dev.wakeup(rp["user"], Profiles(rp["profiles"]))
            out["ddp_wakeup"] = True
        elif before == "rest":
            out["error"] = f"rest mode, but not paired and {why_not_bt}"
        else:
            out["error"] = f"cannot power it on from {before}: {why_not_bt}"
        if not args.dry_run and "error" not in out:
            t = time.monotonic()
            if wait_on(ip, args.on_timeout):
                out["seconds_to_on"] = round(time.monotonic() - t, 1)
                step("it answers as on")
            else:
                out["error"] = f"it did not answer as on within {args.on_timeout:.0f} s"
    wanted = args.youtube == "always" or (args.youtube == "auto" and before == "off")
    if not wanted:
        out["youtube"] = {"opened": False, "reason": f"--youtube {args.youtube} with the console {before} at start"}
    elif args.dry_run:
        out["youtube"] = {"would": "open it once on, if no jailbreak port answers"}
    elif "error" in out:
        out["youtube"] = {"opened": False, "reason": "the console did not end up on"}
    else:
        found = open_ports(ip, [int(x) for x in args.ports.split(",") if x.strip()])
        if found:
            out["youtube"] = {"opened": False, "reason": f"the jailbreak is already loaded (ports {found} answer)"}
        else:
            out["youtube"] = run_async(open_youtube(cfg, args.youtube_timeout))
            if out["youtube"].get("opened"):
                # Y2JB loads its payloads: the jailbreak's ports start answering.
                step("YouTube opened; waiting for the jailbreak's ports (up to 90 s)")
                end = time.monotonic() + 90
                while time.monotonic() < end and not out.get("jailbreak_ports"):
                    time.sleep(3)
                    out["jailbreak_ports"] = open_ports(ip, [int(x) for x in args.ports.split(",") if x.strip()])
                out["jailbreak_loaded"] = bool(out.get("jailbreak_ports"))
        step("YouTube opened" + (f"; jailbreak loaded (ports {out['jailbreak_ports']})" if out.get("jailbreak_loaded")
                                 else "; the jailbreak's ports did not answer within 90 s"
                                 if "jailbreak_loaded" in out else "")
             if out["youtube"].get("opened") else
             f"YouTube not opened: {out['youtube'].get('reason') or out['youtube'].get('error')}")
    out["ok"] = "error" not in out and (not wanted or args.dry_run or out["youtube"].get("opened")
                                        or "already loaded" in out["youtube"].get("reason", ""))
    return out


def cmd_off(args, cfg: dict) -> dict:
    """Put the console into rest mode over Remote Play, using the saved pairing (the mirror of the DDP WAKEUP)."""
    ip = cfg.get("ip") or args.ip
    if not ip:
        raise ValueError(f"no console IP address: run {PAIR_HINT}")
    if not cfg.get("remoteplay"):
        raise ValueError(f"not paired for Remote Play: run {PAIR_HINT}")
    before = console_state(ip)["state"]
    out: dict = {"before": before}
    if before in ("off", "rest"):
        step(f"the console is already {'off' if before == 'off' else 'in rest mode'}")
        out["ok"] = True
        return out
    RPDevice, Profiles, _ = load_remoteplay()
    rp = cfg["remoteplay"]
    dev = RPDevice(ip)
    status = dev.get_status() or {}
    user = rp["profiles"][rp["user"]]
    if not user.get("hosts") and rp.get("keys") and status.get("host-id"):
        # A pairing imported from rp goes under the host-id the console reports (DDP), as pyremoteplay keeps it.
        user["hosts"] = {status["host-id"]: {"type": status.get("host-type", "PS5"), "data": rp.pop("keys")}}
        save_config(cfg)
    step("sending standby (rest mode) over Remote Play")
    ok = dev.standby(rp["user"], Profiles(rp["profiles"]))
    if ok:
        step("standby sent; the console is going to rest mode")
    out["ok"] = bool(ok)
    if not ok:
        out["error"] = "the console did not accept the standby command"
    return out


def main() -> int:
    try:   # before argparse: --help has ✕ in it, which a Windows console code page cannot print
        sys.stderr.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", default="run",
                    choices=["run", "off", "status", "reference", "capture", "import-rp"],
                    help="run (default): power on and open YouTube; off: standby (rest mode) over Remote Play; "
                         "status; reference: redo the YouTube step; capture: test the session; "
                         "import-rp: use a profile paired with rp")
    ap.add_argument("--pair", action="store_true",
                    help="first-time setup: console, controller over USB, Remote Play data and YouTube")
    ap.add_argument("--youtube", choices=["auto", "always", "never"], default="auto",
                    help="auto (default): only after a cold boot")
    ap.add_argument("--force", action="store_true", help="power on without asking first (auto then skips YouTube)")
    ap.add_argument("--dry-run", action="store_true", help="power on nothing and open nothing: say what it would do")
    ap.add_argument("--rehearse", action="store_true",
                    help="go as far as YouTube selected and do not press ✕ (the console must already be on)")
    ap.add_argument("--ports", default=JAILBREAK_PORTS, help=f"the jailbreak's ports ({JAILBREAK_PORTS})")
    ap.add_argument("--on-timeout", type=float, default=90.0, help="seconds to wait for the console to be on (90)")
    ap.add_argument("--youtube-timeout", type=float, default=90.0, help="seconds to get a Remote Play session (90)")
    ap.add_argument("--resolution", choices=["360p", "540p", "720p", "1080p"],
                    help="what the Remote Play session asks for (1080p by default)")
    ap.add_argument("--ip", help="console IP address (status, import-rp)")
    ap.add_argument("--adapter", default="hci0", help="Bluetooth adapter (hci0)")
    ap.add_argument("--profile", help="import-rp: the rp profile name")
    ap.add_argument("--media", action="store_true", help="capture: also go to the Media row")
    ap.add_argument("--from-image", help="reference: from a saved 1920x1080 picture instead of the console")
    ap.add_argument("--slot", type=int, help="reference --from-image: YouTube's number in row.png")
    ap.add_argument("-v", "--verbose", action="store_true", help="library logs on stderr")
    args = ap.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING, stream=sys.stderr,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if not args.verbose:
        # pyremoteplay logs harmless noise on every session ("Received unit out of order", the audio resampler);
        # what matters is reported by this script itself.
        logging.getLogger("pyremoteplay").setLevel(logging.CRITICAL)
    cfg = load_config()
    if args.resolution:
        cfg["resolution"] = args.resolution
    try:
        if args.pair:
            out = cmd_pair(args, cfg)
        elif args.command == "run":
            if not args.dry_run:
                missing = missing_setup(cfg, platform.system() == "Linux" and not args.rehearse)
                if missing:
                    say(GUIDE.replace("{pair}", PAIR_HINT))
                    say(ACCOUNT_ID_HELP + "\n")
                    raise ValueError(f"missing setup ({', '.join(missing)}): run {PAIR_HINT} first")
            out = cmd_run(args, cfg)
        elif args.command == "off":
            out = cmd_off(args, cfg)
        elif args.command == "status":
            ip = args.ip or cfg.get("ip")
            if not ip:
                raise ValueError("--ip is missing")
            out = {"ok": True, **console_state(ip)}
        elif args.command == "reference":
            out = cmd_reference(args, cfg)
        elif args.command == "capture":
            out = cmd_capture(args, cfg)
        else:
            if not args.profile:
                raise ValueError("import-rp needs --profile")
            out = cmd_import_rp(args, cfg)
    except ValueError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False), flush=True)
        return 2
    except Exception as e:  # noqa: BLE001
        out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    out["seconds"] = round(time.monotonic() - T0, 1)
    print(json.dumps(out, ensure_ascii=False), flush=True)
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
