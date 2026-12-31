#!/bin/zsh
set -eu
cd -- "$(dirname -- "$0")"
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
    echo '请先配置项目的 .venv 运行环境。'
    exit 1
fi
exec .venv/bin/python local_study.py
