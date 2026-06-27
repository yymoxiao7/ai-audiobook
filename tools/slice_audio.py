#!/usr/bin/env python3
"""
音频素材切片脚本
- 输入：长音频文件（wav/mp3 等 pydub 支持的格式）
- 输出：切片目录下的 {i:03d}.wav
- 先用 pydub.detect_nonsilent 按静音检测切割，
  再合并相邻短片段，保证训练所需 3-15 秒长度。
"""

import argparse
import os
from pathlib import Path

from pydub import AudioSegment
from pydub.silence import detect_nonsilent

# 默认配置
DEFAULT_INPUT_WAV = "audio_raw/merged.wav"
DEFAULT_OUTPUT_DIR = "slices"
DEFAULT_MIN_SILENCE_LEN = 300       # ms
DEFAULT_SILENCE_THRESH = -40        # dBFS
DEFAULT_MIN_DURATION_MS = 3 * 1000  # 保留最短 3 秒
DEFAULT_MAX_DURATION_MS = 15 * 1000 # 保留最长 15 秒
DEFAULT_TARGET_DURATION_MS = 10 * 1000       # 合并目标时长
DEFAULT_FORCE_SPLIT_DURATION_MS = 12 * 1000  # 超过最大长度时按 12 秒强制切分


def export_slice(audio: AudioSegment, idx: int, output_dir: Path) -> dict:
    output_path = output_dir / f"{idx:03d}.wav"
    audio.export(output_path, format="wav")
    return {
        "file": str(output_path),
        "duration": len(audio) / 1000,
        "status": "saved",
    }


def slice_audio(
    input_wav: str,
    output_dir: str,
    min_silence_len: int = DEFAULT_MIN_SILENCE_LEN,
    silence_thresh: int = DEFAULT_SILENCE_THRESH,
    min_duration_ms: int = DEFAULT_MIN_DURATION_MS,
    max_duration_ms: int = DEFAULT_MAX_DURATION_MS,
    target_duration_ms: int = DEFAULT_TARGET_DURATION_MS,
    force_split_duration_ms: int = DEFAULT_FORCE_SPLIT_DURATION_MS,
) -> list[dict]:
    audio = AudioSegment.from_wav(input_wav)
    sample_rate = audio.frame_rate
    channels = audio.channels

    print(f"加载音频：{input_wav}")
    print(f"时长：{len(audio) / 1000:.2f}s，采样率：{sample_rate}Hz，声道数：{channels}")

    nonsilent_ranges = detect_nonsilent(
        audio,
        min_silence_len=min_silence_len,
        silence_thresh=silence_thresh,
    )
    print(f"检测到 {len(nonsilent_ranges)} 个非静音区间")

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 清空旧切片
    for old_file in out_path.glob("*.wav"):
        old_file.unlink()
    print(f"已清空 {output_dir}/ 下的旧切片")

    slices_info: list[dict] = []
    idx = 0
    buffer_segment: AudioSegment | None = None
    buffer_start_ms: int = 0

    for i, (start_ms, end_ms) in enumerate(nonsilent_ranges):
        segment = audio[start_ms:end_ms]

        if buffer_segment is None:
            buffer_segment = segment
            buffer_start_ms = start_ms
        else:
            # 合并中间的实际音频（包含原本静音间隙）
            prev_end_ms = buffer_start_ms + len(buffer_segment)
            gap = audio[prev_end_ms:start_ms]
            buffer_segment = buffer_segment + gap + segment

        buffer_duration = len(buffer_segment)

        # 达到目标长度，或下一个片段会让它超过最大长度，则保存
        is_last = i == len(nonsilent_ranges) - 1
        next_would_overflow = False
        if not is_last:
            next_start, next_end = nonsilent_ranges[i + 1]
            next_segment = audio[next_start:next_end]
            # 预估加上下一个片段后长度
            next_total = buffer_duration + len(audio[buffer_start_ms + buffer_duration:next_start]) + len(next_segment)
            if next_total > max_duration_ms:
                next_would_overflow = True

        if buffer_duration >= target_duration_ms or next_would_overflow or is_last:
            if buffer_duration < min_duration_ms:
                # 最后剩余片段过短，无法组成有效切片
                slices_info.append({
                    "start": buffer_start_ms / 1000,
                    "end": (buffer_start_ms + buffer_duration) / 1000,
                    "duration": buffer_duration / 1000,
                    "status": "skipped_too_short",
                })
            elif buffer_duration <= max_duration_ms:
                idx += 1
                info = export_slice(buffer_segment, idx, out_path)
                info["start"] = buffer_start_ms / 1000
                info["end"] = (buffer_start_ms + buffer_duration) / 1000
                slices_info.append(info)
                print(f"保存 [{idx:03d}] {info['file']}  ({info['duration']:.2f}s)")
            else:
                # 超过最大长度，按 force_split_duration_ms 强制切分
                for split_start in range(0, buffer_duration, force_split_duration_ms):
                    split_end = min(split_start + force_split_duration_ms, buffer_duration)
                    split_segment = buffer_segment[split_start:split_end]
                    split_duration = len(split_segment)
                    if split_duration < min_duration_ms:
                        slices_info.append({
                            "start": (buffer_start_ms + split_start) / 1000,
                            "end": (buffer_start_ms + split_end) / 1000,
                            "duration": split_duration / 1000,
                            "status": "skipped_too_short",
                        })
                        continue
                    idx += 1
                    info = export_slice(split_segment, idx, out_path)
                    info["start"] = (buffer_start_ms + split_start) / 1000
                    info["end"] = (buffer_start_ms + split_end) / 1000
                    slices_info.append(info)
                    print(f"保存 [{idx:03d}] {info['file']}  ({info['duration']:.2f}s)")

            buffer_segment = None

    print(f"\n共生成 {idx} 个有效切片")
    return slices_info


def main():
    parser = argparse.ArgumentParser(description="音频素材切片脚本")
    parser.add_argument("-i", "--input", type=str, default=DEFAULT_INPUT_WAV, help=f"输入音频文件路径（默认：{DEFAULT_INPUT_WAV}）")
    parser.add_argument("-o", "--output", type=str, default=DEFAULT_OUTPUT_DIR, help=f"输出切片目录（默认：{DEFAULT_OUTPUT_DIR}）")
    parser.add_argument("--min-silence-len", type=int, default=DEFAULT_MIN_SILENCE_LEN, help=f"最小静音长度/ms（默认：{DEFAULT_MIN_SILENCE_LEN}）")
    parser.add_argument("--silence-thresh", type=int, default=DEFAULT_SILENCE_THRESH, help=f"静音阈值/dBFS（默认：{DEFAULT_SILENCE_THRESH}）")
    parser.add_argument("--min-duration", type=int, default=DEFAULT_MIN_DURATION_MS, help=f"最短切片长度/ms（默认：{DEFAULT_MIN_DURATION_MS}）")
    parser.add_argument("--max-duration", type=int, default=DEFAULT_MAX_DURATION_MS, help=f"最长切片长度/ms（默认：{DEFAULT_MAX_DURATION_MS}）")
    parser.add_argument("--target-duration", type=int, default=DEFAULT_TARGET_DURATION_MS, help=f"合并目标长度/ms（默认：{DEFAULT_TARGET_DURATION_MS}）")
    parser.add_argument("--force-split-duration", type=int, default=DEFAULT_FORCE_SPLIT_DURATION_MS, help=f"强制切分长度/ms（默认：{DEFAULT_FORCE_SPLIT_DURATION_MS}）")
    args = parser.parse_args()

    slice_audio(
        input_wav=args.input,
        output_dir=args.output,
        min_silence_len=args.min_silence_len,
        silence_thresh=args.silence_thresh,
        min_duration_ms=args.min_duration,
        max_duration_ms=args.max_duration,
        target_duration_ms=args.target_duration,
        force_split_duration_ms=args.force_split_duration,
    )


if __name__ == "__main__":
    main()
