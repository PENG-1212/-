#!/usr/bin/env bash
# Web 演示页面启动脚本
set -e
cd "$(dirname "$0")"
exec python3 web/app.py "$@"
