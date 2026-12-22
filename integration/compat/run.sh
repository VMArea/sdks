#!/usr/bin/env bash
# Installs the current official compatible packages (JavaScript and Python) into a temp folder and runs both suites against the harness named by VMAREA_TEST_ENV.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp "$here/package.json" "$here/js.test.mjs" "$tmp/"
(cd "$tmp" && npm install --silent --no-audit --no-fund && node -p "'compat js ' + require('e2b/package.json').version" && node --test js.test.mjs)
python3 -m venv "$tmp/venv"
"$tmp/venv/bin/pip" install --quiet e2b pytest
"$tmp/venv/bin/pip" show e2b | sed -n '1,2p'
"$tmp/venv/bin/python" -m pytest -q "$here/py/test_compat.py"
