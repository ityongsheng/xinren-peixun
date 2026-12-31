#!/bin/zsh
set -eu
cd -- "$(dirname -- "$0")"
umask 077
if [[ ! -f data/studio.db ]]; then echo "当前目录没有已创建的带教数据库。"; exit 1; fi
.venv/bin/python backup.py
echo '已检查备份。备份含企业资料和个人学习记录，请限制访问。'
/usr/bin/open "$PWD/data/backups"
