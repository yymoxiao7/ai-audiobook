#!/usr/bin/env bash
# 环境安装脚本
set -e

echo "===== audiobook-engine 环境安装 ====="

python3 -m venv venv
# shellcheck source=/dev/null
source venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

echo ""
echo "请设置环境变量 SILICONFLOW_API_KEY："
echo "  export SILICONFLOW_API_KEY=sk-xxx"
echo ""
echo "环境安装完成。激活命令："
echo "  source venv/bin/activate"
