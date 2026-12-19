#!/usr/bin/env bash
# 安装本仓库的测试和哼唱验证依赖。不调用付费服务。
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"
# basic-pitch 0.4 在 Linux + Python 3.12 上声明了装不上的 TensorFlow。
# 推理只用包内的 ONNX 权重，所以跳过它的依赖解析，再由上面的依赖补齐运行库。
python -m pip install "basic-pitch==0.4.0" --no-deps
python -m pip install "setuptools>=68,<81"
python -m pip install "psycopg[binary]>=3.2"
