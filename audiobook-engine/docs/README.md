# audiobook-engine

同人文有声书自动化生成引擎，基于 GPT-SoVITS v2、htdemucs_ft 人声分离、pydub 混音与 ffmpeg。

## 功能特性

- **角色声音训练**：人声分离 → VAD 切片 → ASR 标注 → GPT-SoVITS 训练脚本生成
- **文本智能解析**：LLM（DeepSeek via SiliconFlow）将同人文解析为带角色、情绪、场景、音效的结构化脚本
- **语音合成**：本地/远程 GPT-SoVITS 推理，支持旁白慢速、对话常速
- **动态时间轴**：根据每段语音实际时长自动计算起始时间，音效提前触发
- **多轨道混音**：语音 + 音效 + BGM，支持 BGM ducking、淡入淡出、循环铺设

## 快速开始

```bash
cd audiobook-engine
pip install -r requirements.txt

# 使用默认配置生成有声书
PYTHONPATH=src python - <<'PY'
from src.pipeline import AudiobookPipeline
pipeline = AudiobookPipeline()
raw_text = open("stories/winter_rain_snow/raw.txt", encoding="utf-8").read()
pipeline.run("winter_rain_snow", raw_text)
PY
```

## 目录说明

- `src/`: 核心代码（三阶段流水线）
- `config/`: YAML 配置文件
- `characters/`: 角色模型与元数据
- `assets/`: 音效与 BGM 素材库
- `stories/`: 故事工作区
- `scripts/`: 一键脚本
- `docs/`: 文档
- `tests/`: 测试
- `legacy/`: 原始代码备份
