# PS5 YouTube auto-jailbreak for Home Assistant

One button in Home Assistant that powers on a PS5 over Bluetooth, opens YouTube and loads the jailbreak.

There are three ways to run the same code:

- **`oneclick-youtube-autojailbreak/`**: a Home Assistant **add-on** for HA OS / Supervised, with a web page in the sidebar for pairing and running. See [`DOCS.md`](oneclick-youtube-autojailbreak/DOCS.md).
- **`deploy/`**: for **HA Container** (no add-on supervisor). A Docker Compose service on port `8731`, plus a YAML package that adds the button, sensors and a PS5 switch to Home Assistant.
- **Without Docker** (plain Python on Linux, Windows or macOS): see [Run it without Docker](#run-it-without-docker) below.

## What you need

- A Raspberry Pi (or another Linux host with Bluetooth) close to the PS5.
- On the PS5: Media tab > YouTube > OPTIONS > "Keep on Home".
- For the one-time pairing: a controller already paired with the PS5 (a spare is best), a USB data cable, your PS5 profile's AccountId, and a Remote Play link PIN.

Pairing stores secrets in `config.json`. Never commit or share that file.

## Install, then where to go

### Option 1: Home Assistant add-on (HA OS / Supervised)

1. Copy the `oneclick-youtube-autojailbreak` folder into Home Assistant's `addons` folder (for example with the Samba
   share add-on: `\\homeassistant.local\addons`).
2. **Settings > Add-ons > Add-on Store > ⋮ > Check for updates.**
3. Under **Local add-ons**, open it > **Install** > **Start**, and turn on **Show in sidebar**.

**Then:** click **PS5 AutoJB** in the Home Assistant sidebar and press **Pair (first time)** with the PS5 on. When pairing
is done, the add-on creates:
- `script.ps5_youtube_jailbreak`: the button. Put it on a dashboard or use it in automations.
- `sensor.ps5_youtube_jailbreak`: the result of the last run.

If something fails, check the add-on's **Log** tab. More detail is in [`DOCS.md`](oneclick-youtube-autojailbreak/DOCS.md).

### Option 2: HA Container (Docker Compose)

1. Copy `server.py`, `ps5_youtube.py`, `index.html`, `requirements.txt` and `icon.png` from
   `oneclick-youtube-autojailbreak/` into `deploy/ps5-youtube/`.
2. Run it on the same host as Home Assistant: `cd deploy && docker compose up -d --build`. To add it to an existing
   stack, copy the `ps5-youtube` service from [`deploy/docker-compose.yml`](deploy/docker-compose.yml).
3. Copy `deploy/home-assistant/packages/ps5_youtube.yaml` into Home Assistant's `packages` folder. Packages must be turned
   on in `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
   Then restart Home Assistant.

**Then:** open **`http://<host>:8731`** in a browser (for example `http://raspberrypi.local:8731`) and press
**Pair (first time)** with the PS5 on. That page also has Run and Status. In Home Assistant you get:
- `script.ps5_youtube_jailbreak`: the button.
- `switch.living_room_ps5`: on = power on + jailbreak, off = rest mode.
- `sensor.ps5_youtube_run` (last run) and `sensor.ps5_power` (on / rest / off).

To show the page in the sidebar: **Settings > Dashboards > Add dashboard > Webpage**, with URL `http://<host>:8731/`.
If something fails: `docker logs ps5-youtube`.

### Option 3: Without Docker

See [Run it without Docker](#run-it-without-docker) below. **Then:** run `python ps5_youtube.py --pair` in the
terminal, or on Linux/macOS start `server.py` and open `http://<this computer>:8731`.

## The web page (`index.html`)

`index.html` is the control page that `server.py` serves on port `8731`. The add-on shows it in the sidebar, and in the
other setups you open `http://<host>:8731`. It must be in the same folder as `server.py`, `ps5_youtube.py` and `icon.png`.

**At the top:** a picture of the console with a light that shows its live state: **grey** off, **amber** rest mode,
**blue** on, **green** jailbreak loaded (also shown as **✓ Jailbroken**).

**Buttons:**

| Button | What it does |
|---|---|
| **Power on + Jailbreak** | The everyday button: powers on from fully off, opens YouTube and checks that the jailbreak loaded. |
| **Rest mode** | Puts the PS5 into rest mode over Remote Play. |
| **Pair** | The one-time setup: console, controller over USB, Remote Play and the YouTube reference. |
| **Open YouTube anyway** | Opens YouTube even if the PS5 was already on (use it only if the jailbreak isn't answering). |
| **Check status** | Shows whether the PS5 is on, in rest mode or off. |
| **Stop** | Cancels the current run. |

**Console output:** shows the script's progress live. When it asks a question (during **Pair**, for example), type the
answer in the box underneath and press **Send**. **Enter** sends an empty answer, like pressing Enter in a terminal.
Secret answers (the PIN and passcode) are hidden while you type.

**Top-right icons:** the theme button switches between light and dark. The ⓘ button opens the help panel, which also shows the
Home Assistant entities. In the add-on, that panel has a **Create it** button if the script is missing.

**HTTP API** (what the page and the HA YAML use, handy for your own automations):
- `GET /api/status`: power state (`on` / `rest` / `off`) and whether the jailbreak is loaded.
- `GET /api/state`: the current or last run (running, mode, exit code, output).
- `POST /api/start` with `{"mode": "run"}`: start a run. Modes: `run`, `off`, `pair`, `always`, `status`, `rehearse`, `reference`.
- `POST /api/input` with `{"text": "..."}`: answer the running script. `POST /api/stop`: cancel it.

The page has no login. Only expose it on a network you trust.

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

## Special thanks

Special thanks to [ewoodg](https://www.facebook.com/ewoodg).
