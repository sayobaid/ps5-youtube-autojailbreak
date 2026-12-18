# PS5 AutoJB: one-click YouTube (Y2JB) auto-jailbreak

Powers on a PS5, opens YouTube and confirms the Y2JB jailbreak loaded, all in one command or one button press.
It is plain Python and runs on Linux (e.g. a Raspberry Pi), Windows and macOS. Docker and Home Assistant are optional.

The core is in [`oneclick-youtube-autojailbreak/`](oneclick-youtube-autojailbreak/):

| File | What it is |
|---|---|
| `ps5_youtube.py` | **The script.** Does all the work: pairing, power on, YouTube, jailbreak check. |
| `server.py` | Optional web server for the page below (port `8731`). |
| `index.html` | **The web page:** status light, buttons and a live console for pairing and running. |
| `icon.png`, `requirements.txt` | Logo and Python dependencies. |

## How it works

1. Checks the PS5 over the network (DDP): on, rest mode or off.
2. If it isn't on, powers it on. On Linux it uses Bluetooth, pretending to be a paired controller pressing PS, which
   works even from **fully off**. Otherwise it wakes the PS5 from **rest mode** over the network.
3. If the PS5 was fully off, the jailbreak is gone, so it opens a Remote Play session, goes to the Media row, finds
   YouTube by comparing pictures and opens it. It only presses ✕ when it is sure YouTube is selected.
4. Waits until the jailbreak answers on its ports, then reports the result.

## What you need

- A PS5 jailbroken through YouTube (Y2JB), on the same network as your computer.
- On the PS5: highlight **YouTube** in Media > **OPTIONS** > **Keep on Home**, so it stays where the script looks.
- Remote Play turned on for your profile: Settings > System > Remote Play > **Enable Remote Play**.
- For pairing (once): your profile's **AccountId** and an 8-digit PIN from Settings > System > Remote Play >
  **Link Device**. The pairing wizard explains where to find the AccountId.
- **Python 3.10 or newer** (tested with 3.12).
- *For power-on from fully off (Linux only):* a Bluetooth adapter near the PS5 (a Raspberry Pi's built-in one works
  at about 30 cm), plus a controller already paired with the PS5 and a USB data cable. A **spare controller** is
  best, because its Bluetooth address becomes the computer's "wake" identity.

### What works where

| | Linux (e.g. Raspberry Pi OS) | Windows | macOS |
|---|---|---|---|
| Power on from **fully off** (Bluetooth) | Yes | No | No |
| Power on from **rest mode** (network) | Yes | Yes | Yes |
| Open YouTube + load the jailbreak | Yes | Yes | Yes |
| Web page (`server.py`) | Yes | No (needs `pty`), use the command line | Yes |

Without Bluetooth, leave the PS5 in **rest mode** (not fully off) and turn on Settings > System > Power Saving >
Features Available in Rest Mode > **Stay Connected to the Internet** and **Enable Turning On PS5 from Network**.

## Install

Install in this order: `playdirector` goes first with `--no-deps`. One of its dependencies (`netifaces`) doesn't install
on Windows with Python 3.12+, and the script doesn't need it.

**Linux / macOS**

```bash
git clone https://github.com/sayobaid/ps5-youtube-autojailbreak.git
cd ps5-youtube-autojailbreak/oneclick-youtube-autojailbreak
python3 -m venv .venv
.venv/bin/pip install --no-deps playdirector==0.4.2
.venv/bin/pip install -r requirements.txt
```

On Linux, also install libusb for reading the controller during pairing (`sudo apt install libusb-1.0-0` on
Debian/Raspberry Pi OS). Raw Bluetooth and USB access usually need root, so run the script with `sudo .venv/bin/python ...`.

**Windows (PowerShell)**

```powershell
git clone https://github.com/sayobaid/ps5-youtube-autojailbreak.git
cd ps5-youtube-autojailbreak\oneclick-youtube-autojailbreak
py -m venv .venv
.venv\Scripts\pip install --no-deps playdirector==0.4.2
.venv\Scripts\pip install -r requirements.txt
```

The Linux-only packages in `requirements.txt` are skipped on Windows and macOS automatically.

## After installing: where to go

You have two ways to use it. Both do the same thing.

- **Web page (Linux / macOS):** start the server, then open **`http://<this computer>:8731`** in a browser and press
  **Pair**:
  ```bash
  PS5_AUTO_YT_DIR=~/.ps5-auto-yt-jailbreak .venv/bin/python server.py
  ```
  To open the page from other devices on your network (phone, tablet), add `PS5_ALLOW_ALL=1`, as described below.
- **Command line (any OS, the only option on Windows):** run `python ps5_youtube.py --pair`.

Pair once with the PS5 **on** and your profile in front. After that, one press of **Power on + Jailbreak** (or
running `python ps5_youtube.py`) does everything.

## Command line

Here `python` means the venv's Python: `.venv/bin/python` (Linux/macOS) or `.venv\Scripts\python` (Windows).

```bash
python ps5_youtube.py --pair              # once: console, controller (Linux), Remote Play, YouTube; asks you step by step
python ps5_youtube.py                     # power on and, after a cold boot, open YouTube to load the jailbreak
python ps5_youtube.py --youtube always    # open YouTube even if the PS5 was already on
python ps5_youtube.py --rehearse          # go as far as YouTube selected, without opening it
python ps5_youtube.py status              # on / rest mode / off, touching nothing
python ps5_youtube.py off                 # put the PS5 into rest mode
python ps5_youtube.py --help              # every option
```

It prints progress, then one JSON line with the result. The exit code is `0` on success, `1` on failure and `2` when
setup is missing. The setup is saved in `~/.ps5-auto-yt-jailbreak/config.json` (the `PS5_AUTO_YT_DIR` environment
variable changes the folder). **It holds your pairing keys: never share or commit it.**

## The web page (`index.html`)

`server.py` serves `index.html` on port `8731`. Keep both in the same folder as `ps5_youtube.py` and `icon.png`.

**At the top:** a picture of the console with a light that shows its live state: **grey** off, **amber** rest mode,
**blue** on, **green** jailbreak loaded (also shown as **✓ Jailbroken**).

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

**Top-right icons:** the theme button switches between light and dark. The ⓘ button opens the help panel.

### Server settings (environment variables)

- `PS5_AUTO_YT_DIR`: where the setup is kept. **Set it when running without Docker**, because the default is `/config`
  (the container's folder).
- `PS5_ALLOW_ALL=1`: lets any device on your network open the page. By default only `127.0.0.1` can, and
  `PS5_ALLOWED_IPS` adds specific addresses. **The page has no login**, so only open it up on a network you trust.
- `PORT`: change the port (`8731`).

### HTTP API

The page uses this API, and you can call it from your own scripts or automations:
- `GET /api/status`: power state (`on` / `rest` / `off`) and whether the jailbreak is loaded.
- `GET /api/state`: the current or last run (running, mode, exit code, output).
- `POST /api/start` with `{"mode": "run"}`: start a run. Modes: `run`, `off`, `pair`, `always`, `status`, `rehearse`, `reference`.
- `POST /api/input` with `{"text": "..."}`: answer the running script. `POST /api/stop`: cancel it.

## Optional: run it in Docker

The compose file in [`deploy/`](deploy/) runs the web page as a service on Linux, with Bluetooth and USB passed
through.

1. Copy `server.py`, `ps5_youtube.py`, `index.html`, `requirements.txt` and `icon.png` from
   `oneclick-youtube-autojailbreak/` into `deploy/ps5-youtube/`.
2. `cd deploy && docker compose up -d --build`
3. Open **`http://<host>:8731`** and press **Pair**. Logs: `docker logs ps5-youtube`.

## Optional: Home Assistant

You don't need Home Assistant. If you use it, there are two ways to get a PS5 button in it.

**Home Assistant OS / Supervised: install as an add-on.**
1. Copy the `oneclick-youtube-autojailbreak` folder into Home Assistant's `addons` folder (for example with the Samba
   share add-on: `\\homeassistant.local\addons`).
2. **Settings > Add-ons > Add-on Store > ⋮ > Check for updates.** Under **Local add-ons**, open it > **Install** >
   **Start**, and turn on **Show in sidebar**.
3. Open **PS5 AutoJB** in the sidebar (the same web page as above) and press **Pair**. After pairing, it creates
   `script.ps5_youtube_jailbreak` (a button for dashboards and automations) and `sensor.ps5_youtube_jailbreak` (the last
   result). More detail is in [`DOCS.md`](oneclick-youtube-autojailbreak/DOCS.md).

**Home Assistant Container: use the Docker setup plus a YAML package.**
1. Run the [Docker setup](#optional-run-it-in-docker) on the same host as Home Assistant.
2. Copy [`deploy/home-assistant/packages/ps5_youtube.yaml`](deploy/home-assistant/packages/ps5_youtube.yaml) into
   Home Assistant's `packages` folder, with packages turned on in `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
   Then restart Home Assistant. You get `script.ps5_youtube_jailbreak`, `switch.living_room_ps5` (on = power on +
   jailbreak, off = rest mode), `sensor.ps5_youtube_run` and `sensor.ps5_power`.
3. Optional: to show the page in the sidebar, go to **Settings > Dashboards > Add dashboard > Webpage** and use
   `http://<host>:8731/`.

## Special thanks

Special thanks to [ewoodg](https://www.facebook.com/ewoodg).
