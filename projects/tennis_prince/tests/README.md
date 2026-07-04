# 测试目录

## 用途
存放原创同人文测试片段，验证完整 pipeline（translate → split → generate → assemble）。

## 文件结构
```
tests/
├── novel_segments/          # 同人文片段（中文，300-500字）
│   └── segment_01.txt
└── README.md
```

## 当前配置
- **推理引擎**：GPT-SoVITS v2
- **参考音频**：`projects/tennis_prince/characters/ryoma/assets/selected/ref_002.wav`（裁剪前 0.15s）
- **参考文本**：`まだまだだねまだまだだねまだまだすわ`
- **模型**：`/path/to/yueqianlongma_ja_best_infer.pth`

## 使用方式

1. 将原创同人文片段放入 `novel_segments/`，文件名建议为 `segment_01.txt`、`segment_02.txt` 等。
2. 执行 pipeline：
   ```bash
   python pipeline/novel_to_audio.py \
       --character ryoma \
       --input projects/tennis_prince/tests/novel_segments/segment_01.txt \
       --output projects/tennis_prince/characters/ryoma/final/test_story.wav
   ```
3. 检查输出效果，听音色、语气、断句是否自然。

## 注意事项
- 片段建议 300-500 字，避免过长导致推理不稳定。
- 推荐越前龙马单人视角（独白/内心戏），减少多角色对话带来的语气混乱。
- 本目录中的文本为用户原创作品，无版权问题，可以提交到 Git。
