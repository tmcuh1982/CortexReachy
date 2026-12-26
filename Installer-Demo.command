#!/bin/sh
set -eu
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "Python 3 requis."; exit 1; }
exec python3 -E -s examples/install_demo.py "$@"
