# 网球王子同人音声项目角色表

## 越前龙马（Echizen Ryoma）

- **出处**：《网球王子》
- **性别/年龄**：男 / 12 岁（初一）
- **音色标签**：少年音、清亮、略带傲气、低沉时偏冷
- **常用语言**：日语（原作）、中文（中配同人）
- **代表台词**：
  - 日语：「まだまだだね。」
  - 中文：「你还差得远呢。今天的热身到此为止。」

### 资产路径

| 类型 | 路径 | 说明 |
|---|---|---|
| 原始视频 | `characters/ryoma/assets/raw/` | 5 段配音视频 |
| 提取参考 | `characters/ryoma/assets/raw/reference.wav` | 10.8s 早期参考 |
| 提取参考 v2 | `characters/ryoma/assets/raw/reference_v2.wav` | 77.8s 视频提取音频 |
| 清洗切片 | `characters/ryoma/assets/cleaned/` | 108 段去 BGM 切片 |
| 人工精选 | `characters/ryoma/assets/selected/` | 30 段质量较好切片 |
| 算法精选 | `characters/ryoma/assets/selected/subset/` | 8 段能量分析高亮切片 |
| 核心参考 | `characters/ryoma/assets/selected/ref_002.wav` | 4.43s，V3/Fish 主参考 |
| 拼接参考 | `characters/ryoma/assets/selected/subset/combined_ref_selected.wav` | 90.82s |

### 模型

| 框架 | 版本 | 路径/位置 | 状态 |
|---|---|---|---|
| GPT-SoVITS | V3 LoRA rank 32 | `characters/ryoma/models/ryoma_final_model/` | 中文短句 OK，长句截断 |
| Fish Speech | v1.5 | 远程 `/root/fish-speech-1.5/checkpoints/fish-speech-1.5/` | 日语推理最佳 |

### 测试记录

详见 `characters/ryoma/tests/README.md` 与 `characters/ryoma/README.md`。

### 当前最佳候选

- **日语**：`characters/ryoma/tests/20260627_fish_v1.5_ja_02.wav`
- **中文**：`characters/ryoma/tests/20260627_gsv_v3_cn_05.wav`

---

## 幸村精市（Yukimura Seiichi）

- **状态**：待收录
- **素材**：未收集
- **模型**：未训练
- **备注**：后续按相同规范建立 `characters/yukimura/` 目录。
