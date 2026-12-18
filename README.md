# PS5 YouTube auto-jailbreak for Home Assistant

One button in Home Assistant that powers on a PS5 over Bluetooth, opens YouTube and loads the jailbreak.

There are two ways to package the same code:

- **`oneclick-youtube-autojailbreak/`**: a Home Assistant **add-on** for HA OS / Supervised, with a web page in the sidebar for pairing and running. See [`DOCS.md`](oneclick-youtube-autojailbreak/DOCS.md).
- **`deploy/`**: for **HA Container** (no add-on supervisor). It runs as a Docker Compose service on port `8731`, with a YAML package (`deploy/home-assistant/packages/ps5_youtube.yaml`) that adds the script and sensor. Copy the core files (`server.py`, `ps5_youtube.py`, `index.html`, `requirements.txt`, `icon.png`) from the add-on folder next to `deploy/ps5-youtube/Dockerfile` to build it.

## What you need

- A Raspberry Pi (or another Linux host with Bluetooth) close to the PS5.
- On the PS5: Media tab > YouTube > OPTIONS > "Keep on Home".
- For the one-time pairing: a controller already paired with the PS5 (a spare is best), a USB data cable, your PS5 profile's AccountId, and a Remote Play link PIN.

Pairing stores secrets in `config.json`. Never commit or share that file.
