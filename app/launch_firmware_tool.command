#!/bin/zsh
cd "$(dirname "$0")"
/usr/bin/python3 collect_firmware_ids_web.py --open-browser
