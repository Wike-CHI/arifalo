#!/usr/bin/env bash
# 本仓库的检查入口。GitHub Actions 和 Depot 都调用它。
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/bootstrap.sh
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pytest
python evaluations/audio/run_feasibility.py
