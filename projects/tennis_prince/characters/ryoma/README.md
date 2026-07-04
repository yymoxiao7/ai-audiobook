# 越前龙马（Echizen Ryoma）角色记录

## 角色设定

- **出处**：《网球王子》
- **音色**：12 岁少年音，清亮、略带傲气，低沉时偏冷
- **代表台词**：
  - 日语：「まだまだだね。」
  - 中文：「你还差得远呢。今天的热身到此为止。」

## 资产清单

| 类型 | 路径 | 说明                          |
|---|---|-----------------------------|
| 原始视频 | `assets/raw/` | 5 段配音视频（含 BGM）              |
| 提取参考 | `assets/raw/reference.wav` | 10.8s 早期参考                  |
| 提取参考 v2 | `assets/raw/reference_v2.wav` | 77.8s 视频提取音频                |
| 清洗切片 | `assets/cleaned/` | 108 段，UVR/Demucs 去 BGM      |
| 人工精选 | `assets/selected/` | 30 段质量较好切片                  |
| 算法精选 | `assets/selected/subset/` | 按能量/亮度筛选的 8 段               |
| 核心参考 | `assets/selected/ref_002.wav` | 4.43s，"你还差得远呢"，V3/Fish 主要参考 |
| 拼接参考 | `assets/selected/subset/combined_ref_selected.wav` | 8 段拼接，90.82s                |

## 训练/推理轮次记录

### Round 1：GPT-SoVITS V2 全量训练

| 项 | 内容 |
|---|---|
| 日期 | 2024-06-23 |
| 框架 | GPT-SoVITS V2 |
| 数据 | `assets/cleaned/` 全部切片 |
| 模型 | SoVITS + GPT 全量 |
| 结果 | 完成首个可拼接长音频，存在分段接缝 |
| 试听 | `tests/20260623_gsv_v2_cn_*.wav` |

### Round 2：GPT-SoVITS V3 LoRA 训练

| 项 | 内容 |
|---|---|
| 日期 | 2024-06-25 ~ 2024-06-27 |
| 框架 | GPT-SoVITS V3 |
| SoVITS | `logs_s2_v3_lora_32`，LoRA rank 32，100 epoch |
| GPT | 20 epoch |
| 参考 | `assets/selected/ref_002.wav`（4.43s） |
| 结果 | 中文短句音色接近、自然；长句截断；跨语言受限 |
| 试听 | `tests/20260627_gsv_v3_cn_*.wav` |

### Round 3：Fish Speech v1.5 日语推理

| 项 | 内容 |
|---|---|
| 日期 | 2024-06-27 |
| 框架 | Fish Speech v1.5 |
| 模型 | `fish-speech-1.5` 官方 checkpoint |
| 参考 1 | `assets/selected/` 30 段拼接（347s） |
| 参考 2 | `assets/selected/subset/` 8 段拼接（90s） |
| 文本 | 「まだまだだね。」/「まだまだだね。今日の準備運動はここまでだ。」 |
| 结果 | 日语可懂；30 段参考音色厚重；精选 8 段后更清透 |
| 试听 | `tests/20260627_fish_v1.5_ja_*.wav` |

## 当前最佳候选

- **日语**：`tests/20260627_fish_v1.5_ja_02.wav`
- **中文**：`tests/20260627_gsv_v3_cn_05.wav`

## 待解决问题

1. GPT-SoVITS V3 长句截断 → 需分句合成后拼接。
2. GPT-SoVITS 跨语言（日→中）效果差 → 日语场景改用 Fish Speech。
3. 中文长音频最终拼接需统一响度与去接缝。
