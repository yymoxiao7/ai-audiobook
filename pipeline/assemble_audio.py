#!/usr/bin/env python3
"""
音频拼接模块

使用 Python 标准库 wave 拼接多个 wav 文件，段间插入静音。
不依赖 pydub。
"""

import struct
import wave
from pathlib import Path


def read_wav(path: Path) -> tuple[int, int, bytes]:
    """读取 wav 文件，返回 (channels, framerate, frames)"""
    with wave.open(str(path), "rb") as wf:
        channels = wf.getnchannels()
        framerate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
        sampwidth = wf.getsampwidth()
    return channels, framerate, sampwidth, frames


def write_wav(path: Path, channels: int, framerate: int, sampwidth: int, frames: bytes) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(frames)


def concat_audio_files(
    files: list[Path],
    output_path: Path,
    silence_seconds: float = 0.3,
    target_sample_rate: int | None = None,
) -> Path:
    """
    拼接多个 wav 文件，段间插入静音。

    Args:
        files: 输入 wav 文件列表
        output_path: 输出 wav 路径
        silence_seconds: 段间静音时长（秒）
        target_sample_rate: 如果指定，统一重采样到该采样率（当前实现仅校验一致）

    Returns:
        输出音频路径
    """
    if not files:
        raise ValueError("没有输入音频文件")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 读取第一个文件作为基准
    channels, framerate, sampwidth, first_frames = read_wav(files[0])
    if target_sample_rate:
        framerate = target_sample_rate

    # 校验所有文件格式一致
    for f in files:
        ch, sr, sw, _ = read_wav(f)
        if ch != channels or sr != framerate or sw != sampwidth:
            raise ValueError(
                f"音频格式不一致：{f} (channels={ch}, sr={sr}, width={sw}) "
                f"vs 基准 (channels={channels}, sr={framerate}, width={sampwidth})"
            )

    # 生成静音帧
    silence_frames = int(framerate * silence_seconds)
    silence_bytes = b"\x00" * (silence_frames * channels * sampwidth)

    out_frames = bytearray()
    for i, f in enumerate(files):
        _, _, _, frames = read_wav(f)
        out_frames.extend(frames)
        if i < len(files) - 1:
            out_frames.extend(silence_bytes)

    write_wav(output_path, channels, framerate, sampwidth, bytes(out_frames))
    print(f"[拼接完成] {output_path}，共 {len(files)} 段")
    return output_path


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 4:
        print("用法：python pipeline/assemble_audio.py out.wav seg1.wav seg2.wav ...")
        sys.exit(1)

    out = Path(sys.argv[1])
    files = [Path(p) for p in sys.argv[2:]]
    concat_audio_files(files, out)
