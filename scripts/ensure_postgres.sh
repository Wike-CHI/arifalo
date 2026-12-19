#!/usr/bin/env bash
# 确保本地 PostgreSQL 可连。不创建云数据库，也不调用付费服务。
set -euo pipefail

DSN="${MUSE_DATABASE_URL:-postgresql://muse:muse@127.0.0.1:5432/muse_loop}"

ready() {
  if command -v pg_isready >/dev/null 2>&1; then
    pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1
  else
    return 1
  fi
}

if ! ready; then
  if command -v pg_ctlcluster >/dev/null 2>&1; then
    sudo pg_ctlcluster 16 main start || true
  fi
fi

if ! ready; then
  echo "PostgreSQL 没有在 127.0.0.1:5432 接受连接。" >&2
  exit 1
fi

if sudo -n -u postgres psql -c "SELECT 1" >/dev/null 2>&1; then
  sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname = 'muse'" | grep -q 1 \
    || sudo -u postgres psql -c "CREATE USER muse WITH PASSWORD 'muse' SUPERUSER;"
  sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname = 'muse_loop'" | grep -q 1 \
    || sudo -u postgres psql -c "CREATE DATABASE muse_loop OWNER muse;"
fi

PGPASSWORD=muse psql "$DSN" -c "SELECT 1" >/dev/null
echo "PostgreSQL 已就绪: $DSN"
