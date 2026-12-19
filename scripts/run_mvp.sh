#!/usr/bin/env bash
# 启动本地 MVP。不部署，不调用付费模型。
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
source .venv/bin/activate
export MUSE_DATA_DIR="${MUSE_DATA_DIR:-.muse/mvp}"
export PYDANTIC_AI_NO_BANNER=1
export PYDANTIC_AI_NO_VERSION_CHECK=1
python -m muse_api
