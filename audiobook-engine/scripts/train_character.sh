#!/usr/bin/env bash
# 一键角色训练入口（本地预处理 + 生成远程训练脚本）
set -e

CHARACTER=${1:-}

if [ -z "$CHARACTER" ]; then
    echo "错误：请指定角色名"
    echo "用法：./scripts/train_character.sh <character_name>"
    echo "示例：./scripts/train_character.sh yukimura"
    exit 1
fi

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}/src:${PYTHONPATH}"

cd "${PROJECT_ROOT}"

# TODO: 将原有 train_character.py 的逻辑迁移到新的模块后，改为 python -m src.stage1_voice_training.train_character
# 当前提供调用 legacy 中脚本的兼容方式
if [ -f "legacy/train_character.py" ]; then
    echo "使用 legacy/train_character.py 进行本地预处理..."
    python "legacy/train_character.py" --character "$CHARACTER"
else
    echo "错误：未找到训练入口脚本"
    exit 1
fi
