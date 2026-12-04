#!/bin/sh
# Run a routewise command with Python 3.11 or newer: python3, or uv to fetch one. The entry
# scripts (install, uninstall, update, bin/miss-log) call this with their own name first.
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
command=${1-}
case $command in
  install | uninstall | update) script="$here/install.py" ;;
  miss-log) script="$here/miss_log.py"; shift ;;
  *)
    echo "routewise: unknown command '$command'; run install, uninstall, update or bin/miss-log" >&2
    exit 2
    ;;
esac
if [ ! -f "$script" ]; then
  echo "routewise: $script is missing; run this from inside the routewise folder" >&2
  exit 2
fi
# -E -s: ignore PYTHON* variables and user site-packages, so nothing outside routewise can
# replace a standard module. -B: never write __pycache__ into the routewise folder.
if python3 -E -s -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  exec python3 -E -s -B "$script" "$@"
fi
if command -v uv >/dev/null 2>&1; then
  echo "routewise: no python3 3.11+; running with uv (it may download a Python)" >&2
  exec uv run --no-project --python '>=3.11' python -E -s -B "$script" "$@"
fi
echo "routewise: needs Python 3.11 or newer as python3, or uv to fetch one (https://docs.astral.sh/uv/)" >&2
exit 2
