# 架构设计文档

## 整体架构

```text
┌─────────────────────────────────────────────────────────────┐
│                    AudiobookPipeline                        │
│  orchestrator: 解析配置、调度三个阶段                        │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
    ┌──────────▼──────────┐      ┌───────────▼────────────┐
    │  Stage 1            │      │  Stage 2               │
    │  Voice Training     │      │  Text Parsing          │
    │  - demucs_separator │      │  - llm_parser          │
    │  - vad_detector     │      │  - scene_extractor     │
    │  - asr_labeling     │      │  - emotion_tagger      │
    │  - gpt_sovits_trainer│     │  - sfx_matcher         │
    └──────────┬──────────┘      └───────────┬─────────────┘
               │                              │
               └──────────────┬───────────────┘
                              │
                   ┌──────────▼──────────┐
                   │  Stage 3            │
                   │  Synthesis & Mixing │
                   │  - tts_engine       │
                   │  - timeline_engine  │
                   │  - mixing_engine    │
                   └──────────┬──────────┘
                              │
                   ┌──────────▼──────────┐
                   │  output/*.wav       │
                   └─────────────────────┘
```

## 三个阶段说明

### Stage 1: 角色声音训练

将原始视频/音频处理为可用于 GPT-SoVITS 训练的切片与标注。

1. **Demucs 人声分离** (`demucs_separator.py`)：去除 BGM，保留 vocals。
2. **VAD 切片** (`vad_detector.py`)：基于 Silero VAD 或 pydub 检测语音段，切成 3–15s。
3. **ASR 标注** (`asr_labeling.py`)：生成 `{wav}|{speaker}|{lang}|{text}` 训练列表。
4. **训练配置生成** (`gpt_sovits_trainer.py`)：生成 s2.json / s1.yaml 与远程训练脚本。
5. **角色管理** (`character_manager.py`)：维护角色元数据、模型路径。

### Stage 2: 文本解析

将同人文转换为结构化脚本。

1. **LLM 解析** (`llm_parser.py`)：调用 DeepSeek API，输出带角色、情绪、场景、音效的 JSON。
2. **场景提取** (`scene_extractor.py`)：补充关键词场景标签。
3. **情绪标注** (`emotion_tagger.py`)：为每段选择 BGM 情绪。
4. **音效匹配** (`sfx_matcher.py`)：根据标签从 `config/sfx_mapping.yaml` 查找音效文件。

### Stage 3: 语音合成与混音

1. **TTS 引擎** (`tts_engine.py`)：调用 GPT-SoVITS 生成每段语音，支持语速调整。
2. **时间轴引擎** (`timeline_engine.py`)：根据实际语音时长计算每段起始时间，音效提前 0.3s。
3. **混音引擎** (`mixing_engine.py`)：合并语音、音效、BGM，支持 BGM ducking 与淡入淡出。

## 数据流

1. `raw.txt` → LLM → `script.json`
2. `script.json` + 角色模型 → TTS → `voice_segments/*.wav`
3. `voice_segments/*.wav` → TimelineEngine → `timeline.json`
4. `timeline.json` + assets → MixingEngine → `output/*.wav`

## 关键设计决策

- **配置驱动**：所有参数从 `config/pipeline.yaml` 读取，不硬编码。
- **symlink 引用大文件**：角色模型、原始素材、已生成音频通过符号链接引用，避免移动或复制大文件。
- **本地/远程兼容**：TTS 优先尝试本地 API，失败时回退到远程 SSH/SCP。
- **日志统一**：所有模块使用 `logging`，通过 `utils/logger.py` 配置。
