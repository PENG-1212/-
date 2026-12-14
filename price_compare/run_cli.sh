#!/usr/bin/env bash
# 命令行工具启动脚本
set -e
cd "$(dirname "$0")"
python3 -m price_tool.cli "$@"
