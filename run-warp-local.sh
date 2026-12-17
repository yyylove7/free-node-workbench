#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "需要 Python 3。装好后重新运行本脚本；脚本本身不装系统软件。" >&2
  exit 1
fi
exec python3 client/bootstrap_warp.py "$@"
