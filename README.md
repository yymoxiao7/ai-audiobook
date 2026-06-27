# AI Audiobook — 智能有声书生成

基于角色音色的 **中文同人文 → 日语音频** 生成 pipeline。

当前聚焦《网球王子》角色语音克隆，支持“准备素材 → 远程训练 → 翻译 → 切分 → 远程推理 → 本地拼接”的全流程。

---

## 核心流程

1. **准备素材**：收集角色音视频，放入对应角色目录。
2. **本地预处理**：切片、降噪/分离 BGM、稳定性筛选、ASR 标注。
3. **远程训练**：通过 SSH 上传数据与脚本，在 AutoDL 上训练 Fish Speech 或 GPT-SoVITS v3 模型。
4. **翻译**：输入中文同人文，自动调用 SiliconFlow LLM 翻译为自然日语。
5. **远程推理**：将日语文本分段，远程调用模型生成音频片段。
6. **本地拼接**：使用标准库 `wave` 合并片段，输出完整有声书。

---

## 目录结构

```
ai-audiobook/
├── config/                         # 配置目录（与 projects/ 同级）
│   ├── global.json                 # 全局默认配置
│   └── characters/                 # 角色覆盖配置
│       ├── ryoma.json
│       └── yukimura.json
├── pipeline/                       # 核心 pipeline
│   ├── novel_to_audio.py           # 有声书主入口
│   ├── translate.py                # 中文 → 日语翻译
│   ├── split_text.py               # 日语文本切分
│   ├── generate_audio.py           # 远程音频推理
│   ├── assemble_audio.py           # 音频拼接
│   ├── config_loader.py            # 配置加载与深度合并
│   ├── remote_runner.py            # SSH/SCP 远程执行
│   ├── remote_infer_fishspeech.py  # 远程 Fish Speech v1.5 推理
│   └── remote_infer_gptsovits.py   # 远程 GPT-SoVITS v3 推理
├── projects/                       # 项目/作品目录
│   └── tennis_prince/
│       ├── CHARACTERS.md
│       ├── README.md
│       └── characters/
│           └── {name}/             # 单个角色的完整工作目录
│               ├── assets/
│               │   ├── raw/        # 原始音视频素材
│               │   ├── cleaned/    # 分离 BGM 后的人声切片
│               │   ├── selected/   # 人工筛选后的优质切片
│               │   └── selected/subset/  # 参考音频子集
│               ├── models/         # 训练好的模型权重
│               ├── tests/          # 试听测试音频
│               ├── final/          # 最终合成的有声书
│               └── workspace/      # 训练/推理中间文件
│                   ├── slices/
│                   ├── logs/
│                   └── infer/out/  # 远程推理返回的临时片段
├── tools/                          # 工具脚本
│   ├── slice_audio.py
│   ├── clean_slices.py
│   ├── analyze_stability_30.py
│   ├── check_slices.py
│   ├── select_by_list.py
│   └── run_asr.py
├── requirements.txt                # 本地 Python 依赖
├── .env.example                    # 环境变量模板
├── init_character.py               # 初始化角色目录结构
├── train_character.py              # 9 步训练流水线
└── run_train.sh                    # 一键训练入口
```

---

## 环境准备

```bash
# 1. 创建虚拟环境
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. 安装本地依赖
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 SILICONFLOW_API_KEY 和/或 AUTODL_PASSWORD
```

### `.env` 说明

```bash
# SiliconFlow API Key，用于中文→日语翻译
SILICONFLOW_API_KEY=sk-xxx

# AutoDL SSH 密码（若使用密码登录）
AUTODL_PASSWORD=your-password

# SSH 私钥路径（可选，用于免密登录）
SSH_KEY_PATH=~/.ssh/id_rsa
```

---

## 快速开始

### 1. 初始化新角色

```bash
python init_character.py yukimura \
    --display-name 幸村精市 \
    --source-language ja
```

### 2. 训练角色

```bash
# 放入原始素材
cp /path/to/yukimura_videos/*.mp4 projects/tennis_prince/characters/yukimura/assets/raw/

# 一键训练（本地预处理 + 远程 AutoDL 训练）
./run_train.sh yukimura
```

### 3. 生成有声书

```bash
# novel.txt 是中文同人文，pipeline 会自动翻译为日语
python pipeline/novel_to_audio.py \
    --character ryoma \
    --input novel.txt \
    --output output.wav
```

如果输入已经是日语，可跳过翻译：

```bash
python pipeline/novel_to_audio.py \
    --character ryoma \
    --input novel_ja.txt \
    --output output.wav \
    --no-translate
```

---

## 配置优先级

配置加载规则：

```
config/characters/{name}.json  >  config/global.json
```

- `config/global.json`：全局默认值（远程连接、训练参数、文本切分、音频参数等）。
- `config/characters/{name}.json`：角色专属覆盖项（显示名、参考音频、模型权重等）。

常用角色配置项：

| 键 | 说明 |
|---|---|
| `inference.engine` | 推理引擎：`fish-speech`（推荐）或 `gpt-sovits-v3` |
| `inference.ref_audio` | 参考音频路径 |
| `inference.ref_text` | 参考音频对应的文本 |
| `translation.skip_translation` | 是否跳过翻译（默认 `false`） |
| `remote.*` | SSH/SCP 远程连接信息 |

---

## 重要说明

- **本地不需要安装 GPT-SoVITS / Fish Speech / CUDA**：所有模型训练和推理均通过 SSH 调用远程 AutoDL 完成。本地只负责文本处理、流程编排和音频拼接。
- **推荐推理引擎为 Fish Speech v1.5**：GPT-SoVITS v3 的远程命令行推理尚不稳定，且日语素材上输出中文会有口音。
- **临时片段会保留**：远程推理返回的片段保存在 `projects/tennis_prince/characters/{name}/workspace/infer/out/`，便于调试或重新拼接。
- **素材与模型文件已加入 `.gitignore`**：包括 `.env`、音频文件、模型权重、workspace 中间文件等。

---

## 技术栈

`Python` / `Fish Speech v1.5` / `GPT-SoVITS v3` / `SiliconFlow LLM` / `pydub` / `demucs` / `FFmpeg`

---

## 详细设计文档

- `docs/ja_audio_pipeline_design.md`：日语音频流水线设计

---

> 这是一个兴趣驱动项目，目标是跑通“中文同人文 → 角色日语音色 → 完整有声书”的全流程。
