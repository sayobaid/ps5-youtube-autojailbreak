# oneclick-youtube-autojailbreak: ps5_youtube.py (a copy, see ../sync-addon.sh) and a small web page for it.
# Every dependency comes as a ready-built wheel for musl (no compiler needed); libusb is for reading the controller.
ARG BUILD_FROM
FROM $BUILD_FROM

RUN apk add --no-cache python3 libusb tzdata

COPY requirements.txt /app/
RUN python3 -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check --no-deps playdirector==0.4.2 \
 && /opt/venv/bin/pip install --no-cache-dir --disable-pip-version-check --only-binary=:all: -r /app/requirements.txt

COPY ps5_youtube.py server.py index.html icon.png /app/
CMD ["/opt/venv/bin/python", "-u", "/app/server.py"]
