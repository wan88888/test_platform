#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
for python in venv/bin/python .venv/bin/python; do
  if [[ -x "$python" ]]; then
    exec "$python" scripts/testhub.py "$@"
  fi
done
echo '请先创建 venv/ 或 .venv/ 虚拟环境并安装 requirements.txt。' >&2
exit 1
