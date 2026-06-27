# 复盘索引表

| 文件名 | 日期 | 关键词 | 关联模块 | 状态 | 摘要 |
|---|---|---|---|---|---|
| [2026-06-27_gpt-sovits-v3-cn-ja-mix.md](2026-06-27_gpt-sovits-v3-cn-ja-mix.md) | 2026-06-27 | v3 中文混入日语 | gpt-sovits / 推理合成 | 🟡 已绕过 | prompt_text 与参考音频语言不匹配导致生成混入日语 |
| [2026-06-27_gpt-sovits-webui-fail.md](2026-06-27_gpt-sovits-webui-fail.md) | 2026-06-27 | WebUI 启动失败 | gpt-sovits / 部署环境 | 🔴 未解决 | Gradio 与 Jinja2 版本不兼容，无法打开 WebUI |
| [2026-06-27_fish-speech-tone-iter.md](2026-06-27_fish-speech-tone-iter.md) | 2026-06-27 | Fish Speech 音色迭代 | fish-speech / 语音合成 | 🟡 已绕过 | 单段素材音色不像，多段素材接近但偏厚重 |
| [2026-06-27_autodl-disk-full.md](2026-06-27_autodl-disk-full.md) | 2026-06-27 | AutoDL 磁盘不足 | 云端训练 / 资源管理 | 🟢 已解决 | 磁盘占满，清理日志/缓存/临时文件后释放 |
| [2026-06-25_gpt-sovits-cn-accent.md](2026-06-25_gpt-sovits-cn-accent.md) | 2026-06-25 | GPT-SoVITS 中文口音 | gpt-sovits / 语音合成 | 🟡 已绕过 | 日语素材训练后中文推理有明显口音，为工具底层限制 |
| [2026-06-25_gpt-sovits-voice-gap.md](2026-06-25_gpt-sovits-voice-gap.md) | 2026-06-25 | 音色差距 | gpt-sovits / 语音合成 | 🔴 未解决 | 生成部分与原始素材音色不一致，数据量与模型泛化能力不足 |
| [2026-06-23_auto-dl-cost.md](2026-06-23_auto-dl-cost.md) | 2026-06-23 | AutoDL 成本 | 云端训练 / 成本管理 | 🟢 已解决 | 云端 GPU 按需付费，训练完成后已关机控费 |
| [2026-06-23_ffmpeg-format.md](2026-06-23_ffmpeg-format.md) | 2026-06-23 | ffmpeg 格式转换 | 素材处理 / 音频预处理 | 🟢 已解决 | 切片时 ffmpeg 转换遇到问题，已绕过并完成切片 |
