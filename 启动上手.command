#!/bin/zsh
set -eu
cd -- "$(dirname -- "$0")"
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
export HF_HUB_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export STUDIO_DB="$PWD/data/studio.db"
unset STUDIO_OFFLINE_RULES STUDIO_WEB STUDIO_COOKIE_NAME
URL="http://127.0.0.1:8796"
function studio_ready_here {
    /usr/bin/curl -fsS --max-time 2 --noproxy '*' "$URL/api/health" 2>/dev/null | /usr/bin/grep -q '"service":"onboard-studio"'
}
function show_studio {
    echo "上手 · 新人培训   $URL/"
    if [[ "${STUDIO_HEADLESS:-0}" != 1 ]]; then /usr/bin/open "$URL/"; fi
}
if studio_ready_here; then show_studio; exit 0; fi
if [[ ! -x .venv/bin/python ]]; then
    if ! command -v uv >/dev/null; then echo "请先安装 uv，或按 README 配置 Python 环境。"; exit 1; fi
    uv venv --python 3.13 .venv
    if [[ "$(uname -m)" == arm64 ]]; then uv pip install -r requirements-mac.txt; else uv pip install -r requirements.txt; fi
fi
mkdir -p data
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8796 --no-access-log --log-level warning &
child=$!
trap 'kill -TERM "$child" 2>/dev/null || true' INT TERM HUP EXIT
for step in {1..55}; do
    kill -0 "$child" 2>/dev/null || { echo "启动失败，检查 8796 端口和运行环境。"; exit 1; }
    if studio_ready_here; then
        show_studio
        echo "请保留此窗口。按 Control+C 停止，数据会保留。"
        wait "$child"
        exit 0
    fi
    sleep .25
done
echo '启动超时。请检查 Python 环境。'
exit 1
