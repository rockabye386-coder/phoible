#!/usr/bin/env bash
# Set up and run PHOIBLE Online locally (tested on Debian 13, Python 3.13, PostgreSQL 17).
# Usage: ./run-locally.sh [setup|initdb|start|stop|restart|all]   (default: all)
set -euo pipefail
cd "$(dirname "$0")"
DATA_DIR="${DATA_DIR:-$(pwd)/../phoible-data}"
CLDF="$DATA_DIR/phoible-cldf"
GLOTTOLOG="$DATA_DIR/glottolog"
export PGUSER="${PGUSER:-postgres}"   # clld's initdb shells out to psql/createdb/dropdb

setup() {
  if ! command -v pg_ctlcluster >/dev/null || [ ! -x /usr/lib/postgresql/17/bin/postgres ]; then
    sudo apt-get update && sudo apt-get install -y postgresql-17 libpq-dev python3-dev python3-venv build-essential
  fi
  # development.ini connects as postgres@ over the local socket, so local socket auth must be trust.
  HBA=/etc/postgresql/17/main/pg_hba.conf
  if sudo grep -qE '^local\s+all\s+(postgres|all)\s+peer' "$HBA"; then
    sudo cp -n "$HBA" "$HBA.orig"
    sudo sed -i -E 's/^(local\s+all\s+(postgres|all)\s+)peer/\1trust/' "$HBA"
    sudo pg_ctlcluster 17 main reload 2>/dev/null || true
  fi
  pg_lsclusters | grep -q ' online ' || sudo pg_ctlcluster 17 main start
  [ -d .venv ] || python3 -m venv .venv
  .venv/bin/pip install -U pip
  grep -v '^-e ' requirements.txt > /tmp/phoible-requirements.txt
  .venv/bin/pip install -r /tmp/phoible-requirements.txt
  .venv/bin/pip install -e '.[test]'
  mkdir -p "$DATA_DIR"
  [ -d "$CLDF" ] || git clone --branch v2.0.1 --depth 1 https://github.com/cldf-datasets/phoible "$CLDF"
  [ -d "$GLOTTOLOG" ] || git clone --branch v5.3 --depth 1 https://github.com/glottolog/glottolog "$GLOTTOLOG"
}

initdb() {  # drops and recreates the "phoible" database; takes ~3-4 minutes
  pg_lsclusters | grep -q ' online ' || sudo pg_ctlcluster 17 main start
  .venv/bin/clld initdb development.ini \
    --cldf "$CLDF/cldf/StructureDataset-metadata.json" --glottolog "$GLOTTOLOG"
}

start() {
  pg_lsclusters | grep -q ' online ' || sudo pg_ctlcluster 17 main start
  nohup .venv/bin/pserve development.ini --server-name=public > pserve.log 2>&1 &
  echo $! > pserve.pid
  echo "pserve started (PID $(cat pserve.pid)) on http://0.0.0.0:6543 — log: pserve.log"
}

stop() {
  if [ -f pserve.pid ] && kill "$(cat pserve.pid)" 2>/dev/null; then echo "stopped PID $(cat pserve.pid)"; fi
  rm -f pserve.pid
}

case "${1:-all}" in
  setup) setup ;;
  initdb) initdb ;;
  start) start ;;
  stop) stop ;;
  restart) stop; sleep 1; start ;;
  all) setup; initdb; start ;;
  *) echo "usage: $0 [setup|initdb|start|stop|restart|all]"; exit 1 ;;
esac
