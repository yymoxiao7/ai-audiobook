# 越前龙马合成测试记录

测试音频命名规则：`{日期}_{工具}_{版本}_{语言}_{序号}.wav`

- 工具简称：`gsv` = GPT-SoVITS，`fish` = Fish Speech，`cosy` = CosyVoice
- 版本：`v2`、`v3`、`v1.5`、`2-0.5B`
- 语言：`cn` = 中文，`ja` = 日语

## 测试列表

| 文件名 | 工具/版本 | 参考音频 | 文本/内容 | 说明 | 结果 |
|---|---|---|---|---|---|
| `20260622_cosy_2-0.5B_cn_01.wav` | CosyVoice2-0.5B | 预置音色 `claire` | 你还差得远呢。今天的热身到此为止。 | SiliconFlow API，speed=1.0，基线 | 通用女声，非龙马 |
| `20260623_gsv_v2_cn_01.wav` | GPT-SoVITS V2 | 多段参考 | 长文本章节 | 完整输出 | 首个可拼接长音频 |
| `20260623_gsv_v2_cn_02.wav` | GPT-SoVITS V2 | 同上 | 章节分段 part1 | 分段合成 | 同完整版片段 |
| `20260623_gsv_v2_cn_03.wav` | GPT-SoVITS V2 | 同上 | 章节分段 part2 | 分段合成 | 同完整版片段 |
| `20260623_gsv_v2_cn_04.wav` | GPT-SoVITS V2 | 同上 | 章节分段 part3 | 分段合成 | 同完整版片段 |
| `20260623_gsv_v2_cn_05.wav` | GPT-SoVITS V2 | 同上 | 完整章节 | pydub 拼接 | V2 最终合并版 |
| `20260626_gsv_v3_cn_01.wav` | GPT-SoVITS V3 | `ref_002.wav` | 中文短句 | WebUI/命令行修复后推理 | 短句自然 |
| `20260627_gsv_v3_cn_01.wav` | GPT-SoVITS V3 | `ref_002.wav` | 中文长句 | 新参考音频首次测试 | 音色接近，截断 |
| `20260627_gsv_v3_cn_02.wav` | GPT-SoVITS V3 | `ref_002.wav` | 中文长句 | 参数微调尝试 1 | 仍截断 |
| `20260627_gsv_v3_cn_03.wav` | GPT-SoVITS V3 | `ref_002.wav` | 中文长句 | 参数微调尝试 2 | 仍截断 |
| `20260627_gsv_v3_cn_04.wav` | GPT-SoVITS V3 | `ref_002.wav` | 中文长句 | 参数微调尝试 3 | 仍截断 |
| `20260627_gsv_v3_cn_05.wav` | GPT-SoVITS V3 | `ref_002.wav` | 中文短句 | 短句复测 | 稳定自然 |
| `20260627_fish_v1.5_ja_01.wav` | Fish Speech v1.5 | 30 段拼接（347s） | まだまだだね。 | 多段参考 | 日语可懂，音色厚重 |
| `20260627_fish_v1.5_ja_02.wav` | Fish Speech v1.5 | 精选 8 段（90s） | まだまだだね。今日の準備運動はここまでだ。 | 能量分析筛选 | 音色更清透，当前最佳 |

## 结论

- **日语最佳**：`20260627_fish_v1.5_ja_02.wav`
- **中文最佳**：`20260627_gsv_v3_cn_05.wav`（短句）
- **跨语言**：日语场景优先使用 Fish Speech，中文场景使用 GPT-SoVITS V3。
