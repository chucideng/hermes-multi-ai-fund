#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHONPATH=src python3 src/app.py --serve --open --refresh-seconds "${REFRESH_SECONDS:-1800}"
