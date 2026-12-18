#!/usr/bin/env sh
set -eu
rm -f contanki.ankiaddon
cd contanki
find . -name __pycache__ -type d -prune -exec rm -rf {} +
rm -f meta.json
zip -r ../contanki.ankiaddon . -x '*.pyc' -x '*/__pycache__/*' >/dev/null
