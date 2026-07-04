# 使用指南

## 环境安装

```bash
cd audiobook-engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

需要系统安装 `ffmpeg`：

```bash
# macOS
brew install ffmpeg

# Ubuntu
sudo apt-get update && sudo apt-get install ffmpeg
```

设置 SiliconFlow API Key：

```bash
export SILICONFLOW_API_KEY="your-siliconflow-api-key"
```

## 角色训练流程

1. 将原始视频/音频放入 `characters/{name}/raw_materials/`。
2. （可选）更新 `characters/{name}/metadata.json`。
3. 运行训练脚本：

```bash
./scripts/train_character.sh yukimura
```

该脚本会：
- 提取/合并音频
- Demucs 人声分离
- VAD 切片与质量检查
- ASR 标注
- 生成远程训练脚本

4. 按脚本提示上传数据到 AutoDL 并运行远程训练。

## 有声书生成流程

### 1. 准备故事

在 `stories/{story_id}/raw.txt` 中放入同人文原文。

### 2. 解析文本

```bash
PYTHONPATH=src python -m src.pipeline
```

或编写自定义脚本：

```python
from src.pipeline import AudiobookPipeline
pipeline = AudiobookPipeline()
raw_text = open("stories/winter_rain_snow/raw.txt", encoding="utf-8").read()
pipeline.run("winter_rain_snow", raw_text)
```

### 3. 输出

最终文件位于 `stories/{story_id}/output/{story_id}.wav`。

## 配置说明

主要配置在 `config/pipeline.yaml`：

| 节点 | 说明 |
|------|------|
| `pipeline.tts` | TTS 后端、语速、语言 |
| `pipeline.mixing` | 音量、ducking、淡入淡出 |
| `pipeline.llm` | LLM 服务商、模型、API Key |
| `pipeline.training` | GPT-SoVITS 训练参数 |
| `pipeline.characters` | 角色模型路径与参考文本 |

音效映射：`config/sfx_mapping.yaml`
BGM 映射：`config/bgm_mapping.yaml`
