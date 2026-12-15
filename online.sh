#!/usr/bin/env bash
set -eu
umask 077
cd -- "$(dirname -- "$0")"
if ! command -v uv >/dev/null 2>&1; then
    python3 -m venv .venv-bootstrap
    .venv-bootstrap/bin/python -m pip install --disable-pip-version-check uv==0.13.13
    export PATH="$PWD/.venv-bootstrap/bin:$PATH"
fi
exec uv run --locked --python 3.12 python -m src.online.cli "$@"
