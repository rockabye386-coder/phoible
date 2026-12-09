#!/bin/sh
# Export branch `vercel` into /workspace/phoible-vercel, laid out for `vercel deploy`:
# app.py (entry), vercel.json, .python-version, a slim requirements.txt, the phoible package and production.ini.
set -e
REPO=${REPO:-/workspace/phoible-deploy}
OUT=${OUT:-/workspace/phoible-vercel}
rm -rf "$OUT"
mkdir -p "$OUT"
git -C "$REPO" archive vercel | tar -x -C "$OUT"
cd "$OUT"
cp vercel/app.py app.py
cp vercel/vercel.json vercel.json
cp vercel/python-version .python-version
# runtime requirements only: no test/dev tooling, no browser automation, and not the phoible package itself
# (it is imported directly from ./phoible)
grep -v -i -E '^(selenium|trio|trio-websocket|websocket-client|outcome|pytest|pytest-.*|coverage|flake8|pyflakes|pycodestyle|mccabe|tox|iniconfig|pluggy|pysocks|wsproto|h11|sortedcontainers|-e )' requirements-render.txt > requirements.txt
rm -rf vercel docker Dockerfile .dockerignore render.yaml requirements-render.txt requirements.txt.bak tests docs .github run-locally.sh tox.ini RELEASING.md replacements.json
rm -rf phoible/scripts phoible/egg-info
cat > .vercelignore <<'IGN'
tests
docs
__pycache__
*.pyc
IGN
echo "Vercel tree written to $OUT"; du -sh "$OUT"
