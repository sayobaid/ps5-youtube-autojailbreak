# Standalone (no Supervisor) build of the PS5 YouTube-jailbreak service for the pi-stuff Docker stack.
# It runs server.py (the web page) + ps5_youtube.py directly. Bluetooth (raw HCI) and USB come from the host via
# privileged + network_mode: host + the /run/dbus and /dev/bus/usb mounts in docker-compose.yml. libusb is for pyusb
# (reading the controller during pairing); every Python dependency has an aarch64 wheel, so no compiler is needed.
FROM python:3.12-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends libusb-1.0-0 tzdata \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check --no-deps playdirector==0.4.2 \
 && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check -r /app/requirements.txt

COPY ps5_youtube.py server.py index.html icon.png /app/
WORKDIR /app
CMD ["/opt/venv/bin/python", "-u", "/app/server.py"]
