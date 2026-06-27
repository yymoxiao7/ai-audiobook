# GPT-SoVITS WebUI 启动失败（Gradio 与 Jinja2 版本不兼容）

## 发现时间

2026-06-27

## 关联模块

gpt-sovits / 部署环境

## 现象

1. SSH 连接 AutoDL 成功。
2. 启动 `python webui.py`（带 `is_share=True`）失败。
3. Gradio 前端渲染报错：`TypeError: unhashable type: 'dict'`。
4. 报错位置：`jinja2/environment.py` → `gradio/routes.py` 模板渲染。
5. 没有生成 public/share 链接，WebUI 页面无法打开。

## 根因

当前环境中 Gradio 与 Jinja2 版本不兼容。

## 已尝试

- SSH 连接 AutoDL：成功。
- 启动 `webui.py`（`is_share=True`）：失败。
- 手动推理：因 WebUI 无法访问，未能执行。

## 当前状态

🔴 未解决（GPT-SoVITS WebUI 在此环境下不可用）。

## 后续行动

1. 不依赖 WebUI，改用命令行/API 推理。
2. 或尝试降级/升级 Gradio/Jinja2 版本（风险：可能引发其他依赖冲突）。
3. 长期方案：迁移到 Fish Speech 或其他工具。

## 备注

- 关联复盘：[2026-06-25_gpt-sovits-voice-gap.md](2026-06-25_gpt-sovits-voice-gap.md)

## 复盘人 / 日期

Kimi / 2026-06-27
