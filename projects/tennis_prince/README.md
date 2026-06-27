# 网球王子同人音声项目（Tennis Prince Fan-Audiobook）

基于《网球王子》角色制作的 AI 配音/有声书项目。当前主要角色为越前龙马，后续计划加入幸村精市。

## 项目目录

```
projects/tennis_prince/
├── README.md                       # 本文件
├── CHARACTERS.md                   # 角色总览与音色管理表
└── characters/
    ├── ryoma/                      # 越前龙马
    │   ├── README.md               # 角色训练/推理记录
    │   ├── assets/                 # 原始与清洗素材
    │   │   ├── raw/                # 原始视频/参考音频
    │   │   ├── cleaned/            # 去 BGM 后的全部切片
    │   │   └── selected/           # 人工/算法精选参考切片
    │   ├── models/                 # 训练好的模型文件
    │   ├── tests/                  # 各轮合成试听
    │   └── final/                  # 最终成品（待填充）
    └── yukimura/                   # 幸村精市（占位）
```

## 工具链

- **GPT-SoVITS**：中文音色克隆、V2/V3 全量与 LoRA 训练
- **Fish Speech v1.5**：跨语言/日语推理
- **UVR / Demucs**：人声与 BGM 分离
- **ASR（Whisper/Faster-Whisper）**：参考音频文本标注

## 使用规范

1. 每位角色独立目录：`characters/{name}/`
2. 测试音频命名：`{日期}_{工具}_{版本}_{语言}_{序号}.wav`
3. 参考音频统一放到 `assets/selected/`
4. 训练参数与结果记录在 `characters/{name}/README.md`
5. 测试试听与结论记录在 `characters/{name}/tests/README.md`

## 当前进展

- 越前龙马：已采集视频素材、完成人声分离与切片、完成 GPT-SoVITS V3 LoRA 训练、完成 Fish Speech v1.5 日语测试。
- 幸村精市：待收录。
