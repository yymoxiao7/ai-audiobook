#!/usr/bin/env python3
"""
中文同人文 → 日语音频 主入口

用法：
    python pipeline/novel_to_audio.py \
        --character ryoma \
        --input novel.txt \
        --output projects/tennis_prince/characters/ryoma/final/chapter_01_ja.wav
"""

import argparse
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from pipeline.assemble_audio import concat_audio_files
from pipeline.config_loader import load_config, resolve_path
from pipeline.generate_audio import generate_audio
from pipeline.split_text import split_japanese_text
from pipeline.translate import translate_text


def main():
    parser = argparse.ArgumentParser(description="中文同人文 → 日语音频")
    parser.add_argument("--character", required=True, help="角色名（如 ryoma）")
    parser.add_argument("--input", required=True, help="中文文本文件路径")
    parser.add_argument("--output", required=True, help="输出音频路径")
    parser.add_argument("--no-translate", action="store_true", help="输入文件已经是日语，跳过翻译")
    parser.add_argument("--engine", default=None, help="覆盖推理引擎（fish-speech / gpt-sovits-v3）")
    args = parser.parse_args()

    config = load_config(args.character)
    if args.engine:
        config.setdefault("inference", {})["engine"] = args.engine

    input_path = resolve_path(args.input)
    output_path = resolve_path(args.output)

    print(f"[角色] {config.get('display_name', args.character)}")
    print(f"[输入] {input_path}")
    print(f"[输出] {output_path}")

    # 1. 读取文本
    with open(input_path, "r", encoding="utf-8") as f:
        text = f.read()

    # 2. 翻译（可选）
    skip_translation = config.get("translation", {}).get("skip_translation", False)
    if args.no_translate or skip_translation:
        ja_text = text
        reason = "--no-translate" if args.no_translate else "character.skip_translation=true"
        print(f"[翻译] 跳过（{reason}）")
    else:
        print("[翻译] 中文 → 日语...")
        def on_progress(i, total):
            print(f"  翻译进度：{i}/{total}")
        ja_text = translate_text(text, config, progress_callback=on_progress)
        # 保存中间译文
        ja_text_path = output_path.with_suffix(".ja.txt")
        with open(ja_text_path, "w", encoding="utf-8") as f:
            f.write(ja_text)
        print(f"[保存] 日语译文：{ja_text_path}")

    # 3. 切分
    max_chars = config.get("text_split", {}).get("max_chars", 50)
    split_by = config.get("text_split", {}).get("split_by", "。！？\n")
    segments = split_japanese_text(ja_text, max_chars=max_chars, split_by=split_by)
    print(f"[切分] 共 {len(segments)} 段")
    for i, seg in enumerate(segments[:5], 1):
        print(f"  [{i}] {seg}")
    if len(segments) > 5:
        print(f"  ... 还有 {len(segments) - 5} 段")

    # 4. 合成音频
    print("[合成] 开始远程推理...")
    seg_items = [(i + 1, seg) for i, seg in enumerate(segments)]
    audio_files = generate_audio(seg_items, config)

    if not audio_files:
        raise RuntimeError("没有生成任何音频文件")

    # 5. 拼接
    print("[拼接] 合并音频...")
    silence_seconds = config.get("audio", {}).get("silence_between_segments", 0.3)
    sample_rate = config.get("audio", {}).get("sample_rate")
    concat_audio_files(audio_files, output_path, silence_seconds=silence_seconds, target_sample_rate=sample_rate)

    print(f"\n✅ 完成：{output_path}")


if __name__ == "__main__":
    main()
