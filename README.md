# AI 有声书自动生成

把同人文自动转换为带角色配音、音效、BGM、字幕的有声书视频。

## 功能特性

- **角色克隆**：基于 GPT-SoVITS 训练角色专属音色，也支持直接复用已有音频片段。
- **多情绪/多场景**：自动识别旁白、台词、情绪与场景标签。
- **翻译**：可选中→日翻译（基于 SiliconFlow / DeepSeek），术语库注入保证角色名一致。
- **混音**：语音 + 音效 + BGM 自动编排，语音时段 BGM 自动压低（ducking）。
- **字幕**：按片段时长生成时间轴，底部居中 burned-in 字幕。
- **视频**：静态插画 + 字幕 + 音频一键合成。

## 快速开始

### 环境要求

- **Python**：3.10+
- **FFmpeg**：必须安装并加入 `PATH`
  ```bash
  # macOS
  brew install ffmpeg
  # Ubuntu / Debian
  sudo apt-get update && sudo apt-get install ffmpeg
  ```
- **可选**：本地 GPT-SoVITS 环境（如需重新训练或推理新音色）

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd ai-audiobook
```

### 2. 安装依赖

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入 SILICONFLOW_API_KEY（翻译功能需要）
```

### 4. 配置项目

```bash
cp config.example.yaml config.yaml
# 按需修改 config.yaml 中的路径、角色、TTS 后端等
```

### 5. 一键生成

```bash
python main.py \
  --input projects/tennis_prince/冬天与雪 \
  --output projects/tennis_prince/output/winter.mp4
```

## 项目结构

```
.
├── main.py                              # 一键生成入口
├── config.yaml                          # 全局配置（由用户本地维护，不提交）
├── config.example.yaml                  # 全局配置模板
├── requirements.txt                     # Python 依赖
├── .env.example                         # API Key 模板
├── README.md                            # 本文件
├── scripts/                             # 训练/生成入口脚本
│   ├── run_train.sh                     # 一键训练入口
│   ├── train_character.py               # 角色训练流水线
│   ├── gen_audiobook.sh                 # 旧版 GPT-SoVITS 生成脚本（远程环境专用）
│   ├── run_all.sh                       # 旧版全量脚本
│   └── run_ja_train.sh                  # 旧版日语训练脚本
├── tools/                               # 小工具集合
│   ├── init_character.py                # 初始化角色目录结构
│   ├── call_fish_tts.py                 # Fish Speech TTS 调用示例
│   ├── slice_audio.py                   # 音频切片
│   ├── clean_slices.py                  # 人声分离
│   ├── check_slices.py                  # 切片质量检查
│   └── run_asr.py                       # ASR 标注
├── projects/
│   └── tennis_prince/                   # 示例项目：冬天与雪
│       ├── 冬天与雪                      # 同人文原文
│       ├── CHARACTERS.md                # 角色总览
│       ├── terms.yaml                   # 翻译术语库
│       ├── audio/winter/                # 已生成角色音频
│       ├── pictuer/                     # 静态插画
│       ├── output/                      # 输出目录（被 .gitignore 忽略）
│       ├── characters/                  # 角色资产与模型（大文件被忽略）
│       │   ├── ryoma/
│       │   └── yukimura/
│       └── audiobook/                   # 流水线模块
│           ├── script_parser.py
│           ├── translator.py
│           ├── tts_engine.py
│           ├── mixer.py
│           ├── subtitle.py
│           ├── video.py
│           ├── logger.py
│           └── config.py
├── projects/audio_assets/               # 共享音效/BGM 库
│   ├── 开门声.wav
│   ├── 雪声.mp3
│   ├── 衣服摩擦声.mp3
│   └── 校园言情类有声书配乐浪漫甜蜜温暖.mp3
├── pipeline/                            # 旧版 pipeline（可选）
├── audiobook-engine/                    # 引擎重构目录（可选）
└── retros/                              # 项目复盘记录
```

## 模块说明

| 模块 | 文件 | 职责 |
|---|---|---|
| 配置 | `config.yaml` | 所有路径、API、模型参数集中管理 |
| 剧本解析 | `projects/tennis_prince/audiobook/script_parser.py` | 拆分旁白/台词/情绪/场景 |
| 翻译 | `projects/tennis_prince/audiobook/translator.py` | 中→日 + 术语库注入，默认关闭 |
| TTS | `projects/tennis_prince/audiobook/tts_engine.py` | 默认复用已生成音频；可接入 GPT-SoVITS/CosyVoice |
| 混音 | `projects/tennis_prince/audiobook/mixer.py` | 语音 + 音效 + BGM（ducking） |
| 字幕 | `projects/tennis_prince/audiobook/subtitle.py` | 基于片段时长生成时间轴和 SRT |
| 视频 | `projects/tennis_prince/audiobook/video.py` | 静态图 + 底部居中字幕 + FFmpeg 合成 |
| 日志 | `projects/tennis_prince/audiobook/logger.py` | 每次运行生成 run_id 与血缘日志 |

## 常用命令

```bash
# 仅生成剧本/翻译（dry-run）
python main.py --input projects/tennis_prince/冬天与雪 --dry-run

# 强制重新生成所有中间产物
python main.py --input projects/tennis_prince/冬天与雪 --output projects/tennis_prince/output/winter.mp4 --force

# 跳过翻译
python main.py --input projects/tennis_prince/冬天与雪 --skip-translation
```

## 如何添加新角色

1. 在 `projects/tennis_prince/characters/` 下新建角色目录：
   ```
   characters/new_role/
   ├── README.md
   ├── assets/
   │   ├── raw/          # 原始素材（不提交）
   │   ├── cleaned/      # 去 BGM 切片（不提交）
   │   └── selected/     # 精选参考音频（不提交）
   ├── models/           # 训练好的模型权重（不提交）
   └── tests/            # 试听文件（不提交）
   ```

   也可以直接运行工具脚本自动生成：`python tools/init_character.py new_role --display-name <显示名>`

2. 在 `config.yaml` 的 `tts.gpt_sovits.characters` 下添加该角色的模型路径和参考音频。
3. 在 `config.yaml` 的 `roles` 下添加角色颜色和显示名。
4. 在 `terms.yaml` 中添加角色名翻译术语。
5. 如果剧本解析器无法识别角色，修改 `projects/tennis_prince/audiobook/script_parser.py` 中的 `ROLE_KEYWORDS`。

## 如何训练新音色（可选）

训练不在默认流水线中执行，需手动准备素材后运行训练脚本：

```bash
python scripts/train_character.py \
  --character ryoma \
  --data_dir projects/tennis_prince/characters/ryoma/assets/selected \
  --base_dir /path/to/GPT-SoVITS \
  --remote_host connect.westd.seetacloud.com \
  --remote_port 36315 \
  --remote_password "$AUTODL_PASSWORD"
```

详细流程：

1. **初始化角色**（可选）：`python tools/init_character.py yukimura --display-name 幸村精市`
2. **收集素材**：将角色配音视频/音频放入 `characters/{role}/assets/raw/`。
3. **人声分离**：使用 UVR / Demucs 去 BGM，输出到 `assets/cleaned/`。
4. **切片与精选**：按句切分，挑选质量好的参考音频放入 `assets/selected/`。
5. **训练**：在 GPT-SoVITS 环境中执行训练脚本（见 `scripts/train_character.py --help`）。
6. **部署模型**：将训练好的权重放入 `characters/{role}/models/`。
7. **更新配置**：在 `config.yaml` 中填写模型路径与参考音频。

> 当前项目已提供越前龙马的训练好的 GPT-SoVITS 权重：`characters/ryoma/models/ryoma_final_model/`。

## 技术栈

- **Python 3.10+**
- **FFmpeg**：音视频合成
- **Pillow**：字幕渲染
- **pydub**：音频混音
- **openai-whisper / whisper**：语音识别（可选）
- **GPT-SoVITS**：角色音色克隆（可选，本地或远程）
- **requests / openai**：翻译 API 调用

## 注意事项

- 默认 `tts.backend = existing`，即直接使用 `audio/winter/` 下已生成的音频片段。
- 如需重新推理 TTS，请将 `config.yaml` 中 `tts.backend` 改为 `gpt_sovits` 或 `cosyvoice`，并确保本地环境已安装对应框架。
- 翻译默认关闭（`pipeline.translate: false`），因为目标输出为中文；如需日语音频请开启并配置 API Key。
- API Key 请写入 `.env` 文件，不要在代码或配置中硬编码。

## 免责声明

本项目为同人作品学习用途，仅用于个人研究和非商业创作。项目中涉及的动漫、角色、背景音乐等素材版权归原著作权方所有，如有侵权请联系删除。

## License

MIT
