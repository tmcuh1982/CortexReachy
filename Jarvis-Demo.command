#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x .venv-web/bin/python ]; then
    python=.venv-web/bin/python
elif [ -x .venv-sim/bin/python ]; then
    python=.venv-sim/bin/python
else
    echo "Installer l’environnement Web indiqué dans le README." >&2
    exit 1
fi
unset PYTHONPATH PYTHONHOME
exec "$python" -E -s examples/public_demo.py "$@"
