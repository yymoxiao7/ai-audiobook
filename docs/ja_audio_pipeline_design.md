# 中文同人文 → 日语音频生成流水线设计

## 目标

输入：一篇中文同人文短篇（单角色：越前龙马）  
输出：一段完整的日语音频（.wav）

## 整体流程

```
中文文本
   │
   ▼
[翻译模块] ──→ 日语译文（保留语气和角色特征）
   │
   ▼
[切分模块] ──→ 长度适中的日文段落列表（每段 ≤ 50 字，优先在标点处切分）
   │
   ▼
[合成模块] ──→ 每段生成独立 wav
   │        （使用角色日语模型：Fish Speech v1.5 或 GPT-SoVITS v3）
   ▼
[拼接模块] ──→ 归一化音量、添加适当静音、拼接为单文件
   │
   ▼
输出：projects/tennis_prince/characters/ryoma/final/chapter_01_ja.wav
```

## 模块划分与接口

### 1. `translate_text.py` — 翻译模块

**职责**：调用 LLM API 将中文翻译为日语。

**接口**：

```python
def translate_to_japanese(
    text: str,
    api_key: str,
    model: str = "moonshot-v1-8k",
    base_url: str = "https://api.moonshot.cn/v1",
    character_prompt: str = "",
) -> str:
    """
    将中文文本翻译为日语。

    Args:
        text: 中文原文
        api_key: API Key
        model: 模型名称
        base_url: API 基础地址
        character_prompt: 角色风格提示，例如越前龙马的说话风格

    Returns:
        日语译文
    """
```

**实现要点**：
- 使用 OpenAI 兼容接口（Moonshot / SiliconFlow / OpenAI）
- System prompt 中指定：
  - 目标语言为日语
  - 保留角色口吻（越前龙马的傲娇、简洁、少年感）
  - 输出自然口语，不要书面语
  - 专有名词（人名、招式名）按动漫常用译法保留
- 长文本分段翻译，避免超出模型上下文

### 2. `split_text.py` — 切分模块

**职责**：将日语译文切分为适合合成的短句。

**接口**：

```python
def split_japanese_text(
    text: str,
    max_chars: int = 50,
    delimiters: list[str] = None,
    overlap_chars: int = 0,
) -> list[str]:
    """
    按标点切分日语文本，每段不超过 max_chars 字符。

    Args:
        text: 日语译文
        max_chars: 每段最大字符数
        delimiters: 切分标点（默认：["。」 , "！", "？", "…", "、"]）
        overlap_chars: 段与段之间的重叠字符数（用于上下文连贯，默认 0）

    Returns:
        切分后的文本段列表
    """
```

**实现要点**：
- 优先在 `。` `！` `？` `…` 处切分
- 若单句过长，可在 `、` 处二次切分
- 保证每段语义完整，避免在单词中间切断
- 返回列表中过滤空字符串

### 3. `synthesize_segments.py` — 合成模块

**职责**：为每段日文文本生成音频。

**接口**：

```python
class SynthesisEngine(ABC):
    @abstractmethod
    def synthesize(
        self,
        text: str,
        ref_audio: Path,
        ref_text: str,
        output_path: Path,
        **kwargs,
    ) -> Path:
        """合成单段音频"""

class FishSpeechEngine(SynthesisEngine):
    def __init__(self, checkpoint_dir: Path, device: str = "cuda"):
        ...

class GPTSoVITSEngine(SynthesisEngine):
    def __init__(self, model_dir: Path, version: str = "v3"):
        ...
```

**公共接口**：

```python
def synthesize_segment(
    text: str,
    character_config: dict,
    output_path: Path,
    engine: str = "fishspeech",
) -> Path:
    """
    使用指定引擎合成单段音频。

    Args:
        text: 要合成的日语文本
        character_config: 角色配置（读取 config.json）
        output_path: 输出 wav 路径
        engine: 合成引擎，"fishspeech" 或 "gptsovits"

    Returns:
        输出音频路径
    """
```

**实现要点**：
- Fish Speech 推荐用于日语合成
  - 步骤：VQ 编码 → LLM 生成语义 token → VQGAN 解码
  - 参考音频从 `config.inference.ref_audio` 读取
  - 参考文本从 `config.inference.ref_text` 读取
- GPT-SoVITS 仅作为备选（日语音色好，但中文跨语言有口音问题）
- 对每段使用相同参考音频，保证音色一致
- 失败后支持重试（如调整 temperature）

### 4. `concat_audio.py` — 拼接模块

**职责**：将多段音频拼接为完整文件。

**接口**：

```python
def concat_audio_files(
    files: list[Path],
    output_path: Path,
    silence_ms: int = 300,
    normalize: bool = True,
) -> Path:
    """
    拼接音频文件，段间插入静音，可选音量归一化。

    Args:
        files: 输入 wav 文件列表
        output_path: 输出 wav 路径
        silence_ms: 段间静音时长（毫秒）
        normalize: 是否统一音量

    Returns:
        输出音频路径
    """
```

**实现要点**：
- 使用 pydub 读取并拼接
- 段间插入 200-500ms 静音，模拟自然停顿
- 输出统一采样率（如 24000Hz）
- 可选响度归一化（target_lufs）

### 5. `ja_audio_pipeline.py` — 流水线编排

**职责**：串联以上模块，对外提供单一入口。

**接口**：

```python
def chinese_to_japanese_audio(
    input_text_path: Path,
    character_name: str,
    output_path: Path,
    engine: str = "fishspeech",
    max_chars: int = 50,
    api_key: str = None,
) -> Path:
    """
    中文同人文 → 日语音频 完整流水线。

    Args:
        input_text_path: 中文文本文件路径
        character_name: 角色名（如 ryoma）
        output_path: 输出音频路径
        engine: 合成引擎
        max_chars: 每段最大字符数
        api_key: 翻译 API Key（默认从环境变量读取）

    Returns:
        输出音频路径
    """
```

**实现流程**：

```python
def chinese_to_japanese_audio(...):
    # 1. 读取中文文本
    text = read_text(input_text_path)

    # 2. 翻译为日语
    ja_text = translate_to_japanese(text, api_key=api_key, character_prompt=...)

    # 3. 保存中间译文（便于校对）
    save_intermediate(ja_text, output_path.with_suffix(".ja.txt"))

    # 4. 切分
    segments = split_japanese_text(ja_text, max_chars=max_chars)

    # 5. 逐段合成
    segment_files = []
    for i, seg in enumerate(segments, 1):
        seg_path = output_path.parent / f"{output_path.stem}_seg_{i:03d}.wav"
        synthesize_segment(seg, config, seg_path, engine=engine)
        segment_files.append(seg_path)

    # 6. 拼接
    concat_audio_files(segment_files, output_path)

    # 7. 清理临时段文件（可选）
    cleanup(segment_files)

    return output_path
```

## 配置文件扩展

在角色 `config.json` 中增加 `tts` 字段：

```json
{
  "tts": {
    "engine": "fishspeech",
    "remote_base_dir": "/root/fish-speech-1.5",
    "ref_audio": "projects/tennis_prince/characters/ryoma/assets/selected/subset/combined_ref_selected.wav",
    "ref_text": "まだまだだね。",
    "speed": 1.0,
    "temperature": 0.7,
    "top_p": 0.7,
    "top_k": 20,
    "max_chars": 50,
    "silence_ms": 300
  }
}
```

## 关键问题与解决方案

| 问题 | 解决方案 |
|---|---|
| 翻译丢失角色语气 | System prompt 中加入角色说话风格示例；翻译后人工校对 |
| 切分破坏语义 | 优先在句末标点切分；过长句子在逗号处切分 |
| 段与段音色不一致 | 所有段落使用同一段参考音频和参考文本 |
| 段间衔接生硬 | 段间插入 300ms 静音；整段做响度归一化 |
| 某段合成失败 | 支持单段重试（更换 temperature 或拆成更短句子） |
| 长文本处理 | 翻译和切分均支持长文本；合成段数无硬性上限 |

## 后续实现计划

1. 实现 `translate_text.py`（调用 Moonshot/SiliconFlow）
2. 实现 `split_text.py`（日语切分）
3. 实现 `synthesize_segments.py`（Fish Speech 引擎优先）
4. 实现 `concat_audio.py`（pydub 拼接）
5. 实现 `ja_audio_pipeline.py`（编排入口）
6. 增加 CLI：`python ja_audio_pipeline.py --character ryoma --input chapter_01.txt --output chapter_01_ja.wav`

## 与训练流水线的关系

- 训练流水线产出：`config.json` + 模型文件 + 参考音频
- 日语音频流水线消费：`config.json` 中的 `tts` / `inference` 配置
- 两者通过统一的角色配置系统衔接
