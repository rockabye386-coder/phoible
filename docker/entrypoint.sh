#!/bin/sh
# Start PHOIBLE. With NEON_WS_BRIDGE=1 (default) the database connection goes through a local
# WebSocket bridge (see wsbridge.py) because outbound port 5432 is blocked on Hugging Face Spaces.
set -e
PORT="${PORT:-7860}"
if [ -z "$DATABASE_URL" ]; then
    echo "DATABASE_URL is not set" >&2
    exit 1
fi
if [ "${NEON_WS_BRIDGE:-1}" = "1" ]; then
    NEON_HOST="$(python docker/rewrite_db_url.py host)"
    DATABASE_URL="$(python docker/rewrite_db_url.py url 15432)"
    export DATABASE_URL
    python docker/wsbridge.py "$NEON_HOST" 15432 &
    # wait until the bridge accepts connections
    python - <<'PY'
import socket, time
for _ in range(50):
    try:
        socket.create_connection(('127.0.0.1', 15432), 1).close()
        break
    except OSError:
        time.sleep(0.2)
PY
fi
exec pserve production.ini http_port="$PORT"
