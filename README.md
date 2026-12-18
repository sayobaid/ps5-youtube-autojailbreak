# PS5 YouTube auto-jailbreak for Home Assistant

One button in Home Assistant that powers on a PS5 over Bluetooth, opens YouTube and loads the jailbreak.

There are three ways to run the same code:

- **`oneclick-youtube-autojailbreak/`**: a Home Assistant **add-on** for HA OS / Supervised, with a web page in the sidebar for pairing and running. See [`DOCS.md`](oneclick-youtube-autojailbreak/DOCS.md).
- **`deploy/`**: for **HA Container** (no add-on supervisor). It runs as a Docker Compose service on port `8731`, with a YAML package (`deploy/home-assistant/packages/ps5_youtube.yaml`) that adds the script and sensor. Copy the core files (`server.py`, `ps5_youtube.py`, `index.html`, `requirements.txt`, `icon.png`) from the add-on folder next to `deploy/ps5-youtube/Dockerfile` to build it.
- **Without Docker** (plain Python on Linux, Windows or macOS): see [Run it without Docker](#run-it-without-docker) below.

## What you need

- A Raspberry Pi (or another Linux host with Bluetooth) close to the PS5.
- On the PS5: Media tab > YouTube > OPTIONS > "Keep on Home".
- For the one-time pairing: a controller already paired with the PS5 (a spare is best), a USB data cable, your PS5 profile's AccountId, and a Remote Play link PIN.

Pairing stores secrets in `config.json`. Never commit or share that file.

## Run it without Docker

Everything lives in `oneclick-youtube-autojailbreak/`. The script `ps5_youtube.py` does the work, and `server.py` is an optional web page for it.

### What works where

| | Linux (e.g. Raspberry Pi OS) | Windows | macOS |
|---|---|---|---|
| Power on from **fully off** (Bluetooth) | Yes, with a Bluetooth adapter near the PS5 | No | No |
| Power on from **rest mode** (network) | Yes | Yes | Yes |
| Open YouTube + load the jailbreak (Remote Play) | Yes | Yes | Yes |
| Web page (`server.py`) | Yes | No (needs `pty`), use the command line | Yes |

Without Bluetooth (Windows, macOS, or Linux without an adapter), leave the PS5 in **rest mode**, not fully off, and turn on
Settings > System > Power Saving > Features Available in Rest Mode > **Stay Connected to the Internet** and
**Enable Turning On PS5 from Network**.

You need **Python 3.10 or newer** (tested with 3.12) on the same network as the PS5.

### Install

Install in this order: `playdirector` goes first with `--no-deps`. One of its dependencies (`netifaces`) does not install
on Windows with Python 3.12+, and the script does not need it.

**Linux / macOS**

```bash
git clone https://github.com/sayobaid/ps5-youtube-autojailbreak.git
cd ps5-youtube-autojailbreak/oneclick-youtube-autojailbreak
python3 -m venv .venv
.venv/bin/pip install --no-deps playdirector==0.4.2
.venv/bin/pip install -r requirements.txt
```

On Linux, for Bluetooth power-on and for reading the controller over USB during pairing, also install libusb
(`sudo apt install libusb-1.0-0` on Debian/Raspberry Pi OS). Raw Bluetooth and USB access usually need root, so run
the commands below with `sudo .venv/bin/python ...`.

**Windows (PowerShell)**

```powershell
git clone https://github.com/sayobaid/ps5-youtube-autojailbreak.git
cd ps5-youtube-autojailbreak\oneclick-youtube-autojailbreak
py -m venv .venv
.venv\Scripts\pip install --no-deps playdirector==0.4.2
.venv\Scripts\pip install -r requirements.txt
```

The Linux-only packages in `requirements.txt` are skipped on Windows and macOS automatically.

### Use it from the command line

Below, `python` means the venv's Python: `.venv/bin/python` (Linux/macOS) or `.venv\Scripts\python` (Windows).

```bash
python ps5_youtube.py --pair      # once, with the PS5 ON and your profile in front; it walks you through each step
python ps5_youtube.py             # power on and, after a cold boot, open YouTube to load the jailbreak
python ps5_youtube.py status      # on / rest mode / off, without touching anything
python ps5_youtube.py off         # put the PS5 into rest mode
python ps5_youtube.py --help      # every option
```

Pairing asks for your profile's AccountId and an 8-digit PIN from Settings > System > Remote Play > Link Device
(`--pair` explains where to find each one). The setup is saved in `~/.ps5-auto-yt-jailbreak/config.json`. Set the
`PS5_AUTO_YT_DIR` environment variable to keep it somewhere else.

### Web page (Linux / macOS)

```bash
PS5_AUTO_YT_DIR=~/.ps5-auto-yt-jailbreak PS5_ALLOW_ALL=1 PS5_MANAGE_SCRIPT=0 .venv/bin/python server.py
```

Then open `http://<this computer>:8731` for the Pair / Run / Status buttons.
- `PS5_AUTO_YT_DIR`: where the setup is kept. Without it the server uses `/config`, the add-on's folder.
- `PS5_ALLOW_ALL=1`: serves anyone on your LAN. The page has no login, so leave this out on networks you don't trust
  (by default only `127.0.0.1` can connect; `PS5_ALLOWED_IPS` adds addresses).
- `PS5_MANAGE_SCRIPT=0`: don't create Home Assistant entities. To have it create the button and sensor in Home Assistant
  instead, set `PS5_HA_API=http://<home-assistant>:8123/api` and `PS5_HA_TOKEN=<long-lived access token>`.
- `PORT`: change the port (8731).

To hook it into Home Assistant yourself, `deploy/home-assistant/packages/ps5_youtube.yaml` shows the YAML that the HA
Container setup uses against this same page.
