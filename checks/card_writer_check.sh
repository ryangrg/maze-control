#!/bin/bash
# Check the SD card writer (Ubuntu/pi_cards/write_card.py) on a disk image, in a container
# with the rig's Ubuntu version. Needs Docker. No real drive is written: the container's
# card is a file, reached through a loop device.
cd "$(dirname "$0")/.." || exit 1
docker build -q -t maze-card-check - > /dev/null <<'IMAGE' || exit 1
FROM ubuntu:20.04
COPY --from=ghcr.io/astral-sh/uv:0.9.0 /uv /usr/local/bin/uv
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    ca-certificates dosfstools e2fsprogs eject fdisk libcap2-bin pigz sudo tar udev > /dev/null
RUN uv python install 3.11 && ln -s "$(uv python find 3.11)" /usr/local/bin/python3.11
IMAGE
docker run --rm --privileged -v /dev:/dev -v "$PWD/Ubuntu:/code:ro" -v "$PWD/checks:/checks:ro" \
    -e PYTHONDONTWRITEBYTECODE=1 maze-card-check python3.11 /checks/card_writer_check.py
