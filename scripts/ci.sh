#!/usr/bin/env bash
# 本仓库的检查入口。GitHub Actions 和 Depot 都调用它。
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/bootstrap.sh
scripts/ensure_postgres.sh
# shellcheck disable=SC1091
source .venv/bin/activate
export MUSE_DATABASE_URL="${MUSE_DATABASE_URL:-postgresql://muse:muse@127.0.0.1:5432/muse_loop}"
python -m pytest
python evaluations/audio/run_feasibility.py
