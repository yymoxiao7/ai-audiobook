#!/usr/bin/env python3
from __future__ import annotations
"""
保存角色测试音频与元信息

用法：
    python tools/save_test_result.py \
        --character ryoma \
        --audio test_api_madamada.wav \
        --text "まだまだだね" \
        --meaning "你还差得远呢" \
        --engine fish_speech \
        --model-path "checkpoints/fish-speech-1.5" \
        --remote-host "AutoDL" \
        --text-hash madamada
"""

import argparse
import hashlib
import json
import os
import re
import wave
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_character_config(character: str) -> dict:
    """直接读取角色配置 JSON（不依赖 pipeline 模块，保证独立可运行）"""
    config_path = PROJECT_ROOT / "config" / "characters" / f"{character}.json"
    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def load_display_name(character: str) -> str:
    return load_character_config(character).get("display_name", character)


def load_inference_params(character: str) -> dict:
    cfg = load_character_config(character)
    inference = cfg.get("inference", {})
    audio = cfg.get("audio", {})
    return {
        "engine": inference.get("engine", "fish-speech"),
        "ref_audio": inference.get("ref_audio"),
        "ref_text": inference.get("ref_text"),
        "speed": inference.get("speed", audio.get("speed", 1.0)),
        "temperature": inference.get("temperature", audio.get("temperature", 0.7)),
        "top_p": inference.get("top_p", audio.get("top_p", 0.7)),
        "top_k": inference.get("top_k", audio.get("top_k", 20)),
        "sample_rate": audio.get("sample_rate", 32000),
    }


def make_text_hash(text: str) -> str:
    """
    生成文本短标识：
    - 纯 ASCII 取前 12 个字母数字字符
    - 非 ASCII 取 md5 前 8 位
    """
    ascii_text = re.sub(r"[^a-zA-Z0-9]", "", text)
    if ascii_text:
        return ascii_text[:12]
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:8]


def get_audio_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as wf:
            return wf.getnframes() / wf.getframerate()
    except Exception:
        return None


def main():
    parser = argparse.ArgumentParser(description="保存测试音频与元信息")
    parser.add_argument("--character", required=True, help="角色 ID（如 ryoma）")
    parser.add_argument("--audio", required=True, help="原始测试音频路径")
    parser.add_argument("--text", required=True, help="测试文本")
    parser.add_argument("--meaning", default="", help="测试文本含义（中文）")
    parser.add_argument("--engine", default="fish_speech", help="推理引擎")
    parser.add_argument("--model-path", default="", help="模型路径")
    parser.add_argument("--remote-host", default="AutoDL", help="远程主机/环境")
    parser.add_argument("--text-hash", default=None, help="文件名中的文本短标识（默认自动生成）")
    parser.add_argument("--ref-audio", default=None, help="参考音频路径（覆盖配置）")
    parser.add_argument("--ref-text", default=None, help="参考音频文本（覆盖配置）")
    parser.add_argument("--top-k", type=int, default=None, help="top_k 采样参数")
    parser.add_argument("--top-p", type=float, default=None, help="top_p 采样参数")
    parser.add_argument("--temperature", type=float, default=None, help="temperature 采样参数")
    parser.add_argument("--speed", type=float, default=None, help="语速参数")
    args = parser.parse_args()

    character = args.character
    display_name = load_display_name(character)
    inference_params = load_inference_params(character)

    if args.ref_audio is not None:
        inference_params["ref_audio"] = args.ref_audio
    if args.ref_text is not None:
        inference_params["ref_text"] = args.ref_text
    if args.top_k is not None:
        inference_params["top_k"] = args.top_k
    if args.top_p is not None:
        inference_params["top_p"] = args.top_p
    if args.temperature is not None:
        inference_params["temperature"] = args.temperature
    if args.speed is not None:
        inference_params["speed"] = args.speed

    src_audio = Path(args.audio)
    if not src_audio.is_absolute():
        src_audio = PROJECT_ROOT / src_audio
    if not src_audio.exists():
        raise FileNotFoundError(f"音频文件不存在：{src_audio}")

    char_dir = PROJECT_ROOT / "projects" / "tennis_prince" / "characters" / character
    tests_dir = char_dir / "tests"
    log_dir = char_dir / "log"
    tests_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    mtime = os.path.getmtime(src_audio)
    dt = datetime.fromtimestamp(mtime)
    timestamp_str = dt.strftime("%Y%m%d_%H%M%S")
    iso_ts = dt.strftime("%Y-%m-%dT%H:%M:%S")
    test_id = f"{character}_{timestamp_str}"

    text_hash = args.text_hash or make_text_hash(args.text)
    audio_file = f"{character}_{timestamp_str}_{text_hash}.wav"
    dst_audio = tests_dir / audio_file

    os.replace(src_audio, dst_audio)

    duration = get_audio_duration(dst_audio)

    meta = {
        "test_id": test_id,
        "character": character,
        "display_name": display_name,
        "model_path": args.model_path or inference_params.get("ref_audio", ""),
        "inference_engine": args.engine,
        "parameters": inference_params,
        "generated_audio": {
            "file_name": audio_file,
            "file_path": str(dst_audio.relative_to(PROJECT_ROOT)),
            "duration_seconds": duration,
        },
        "test_text": args.text,
        "test_text_meaning": args.meaning,
        "timestamp": iso_ts,
        "remote_host": args.remote_host,
        "user_evaluation": {
            "voice_similarity": None,
            "naturalness": None,
            "quality": None,
            "notes": None,
        },
    }

    meta_path = log_dir / f"{test_id}.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"✅ 已保存音频：{dst_audio}")
    print(f"✅ 已保存元信息：{meta_path}")
    print(f"   时长：{duration:.3f}s")


if __name__ == "__main__":
    main()
