#!/bin/bash
# 一键训练入口
# 用法：./scripts/run_train.sh yukimura

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

CHARACTER=${1:-}

if [ -z "$CHARACTER" ]; then
    echo "错误：请指定角色名"
    echo "用法：./scripts/run_train.sh <character_name>"
    echo "示例：./scripts/run_train.sh yukimura"
    exit 1
fi

CONFIG_FILE="config/characters/${CHARACTER}.json"

if [ ! -f "$CONFIG_FILE" ]; then
    echo "错误：配置文件不存在：$CONFIG_FILE"
    echo "请先运行：python tools/init_character.py ${CHARACTER} --display-name <显示名>"
    exit 1
fi

set -e
python scripts/train_character.py --character "$CHARACTER"
