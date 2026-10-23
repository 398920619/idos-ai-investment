#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -x "upgrade/.venv/bin/python" ]; then
    PYTHON="upgrade/.venv/bin/python"
else
    PYTHON="python3"
fi
exec "$PYTHON" service_supervisor.py --stop
