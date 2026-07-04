#!/usr/bin/env bash
# 一键有声书生成入口
set -e

STORY_ID=${1:-winter_rain_snow}

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PYTHONPATH="${PROJECT_ROOT}/src:${PYTHONPATH}"

cd "${PROJECT_ROOT}"

python - <<PY
import sys
from pathlib import Path

from src.pipeline import AudiobookPipeline

story_id = "${STORY_ID}"
raw_path = Path(f"stories/{story_id}/raw.txt")
if not raw_path.exists():
    print(f"错误：未找到故事原文 {raw_path}", file=sys.stderr)
    sys.exit(1)

raw_text = raw_path.read_text(encoding="utf-8")
pipeline = AudiobookPipeline()
output = pipeline.run(story_id, raw_text)
print(f"有声书生成完成：{output}")
PY
