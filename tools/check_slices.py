#!/usr/bin/env python3
"""
切片质量检查脚本
- 列出输入目录下所有 wav 文件
- 计算时长并标记异常
- 输出训练可用性统计
"""

import argparse
import os
from pathlib import Path

from pydub import AudioSegment

DEFAULT_SLICES_DIR = "slices"
DEFAULT_MIN_DURATION = 3.0   # 秒
DEFAULT_MAX_DURATION = 15.0  # 秒
DEFAULT_MIN_COUNT = 30
DEFAULT_MIN_TOTAL_MINUTES = 5.0


def format_time(seconds: float) -> str:
    m = int(seconds // 60)
    s = seconds % 60
    return f"{m:02d}:{s:05.2f}"


def check_slices(
    slices_dir: str,
    min_duration: float = DEFAULT_MIN_DURATION,
    max_duration: float = DEFAULT_MAX_DURATION,
    min_count: int = DEFAULT_MIN_COUNT,
    min_total_minutes: float = DEFAULT_MIN_TOTAL_MINUTES,
) -> bool:
    slice_files = sorted(Path(slices_dir).glob("*.wav"))
    if not slice_files:
        print(f"[错误] {slices_dir}/ 目录下没有切片文件")
        return False

    print(f"{'序号':<6}{'文件名':<20}{'时长':<12}{'状态'}")
    print("-" * 60)

    total_duration = 0.0
    valid_count = 0
    anomalies = []

    for i, wav_path in enumerate(slice_files, start=1):
        audio = AudioSegment.from_wav(str(wav_path))
        duration = len(audio) / 1000.0
        total_duration += duration

        status = "OK"
        if duration < min_duration:
            status = "过短"
            anomalies.append(f"{wav_path.name}: {duration:.2f}s < {min_duration}s")
        elif duration > max_duration:
            status = "过长"
            anomalies.append(f"{wav_path.name}: {duration:.2f}s > {max_duration}s")
        else:
            valid_count += 1

        print(f"{i:<6}{wav_path.name:<20}{format_time(duration):<12}{status}")

    print("-" * 60)
    print(f"总片段数：{len(slice_files)}")
    print(f"有效片段数（{min_duration}s ~ {max_duration}s）：{valid_count}")
    print(f"总有效时长：{format_time(total_duration)} ({total_duration / 60:.2f} 分钟)")
    print(f"平均片段时长：{total_duration / len(slice_files):.2f}s")

    print("\n训练标准检查：")
    meets_count = len(slice_files) >= min_count
    meets_duration = (total_duration / 60) >= min_total_minutes
    print(f"  - 片段数 ≥ {min_count}：{'通过' if meets_count else '未通过'} ({len(slice_files)} / {min_count})")
    print(f"  - 总时长 ≥ {min_total_minutes} 分钟：{'通过' if meets_duration else '未通过'} ({total_duration / 60:.2f} / {min_total_minutes})")

    if anomalies:
        print("\n异常切片：")
        for anomaly in anomalies:
            print(f"  - {anomaly}")
    else:
        print("\n未发现异常切片。")

    if meets_count and meets_duration:
        print("\n结论：✅ 达到训练标准")
        return True
    else:
        print("\n结论：❌ 未达到训练标准")
        if not meets_count:
            print(f"  建议：继续补充素材，使总片段数达到 {min_count} 以上。")
        if not meets_duration:
            print(f"  建议：继续补充素材，使总有效时长达到 {min_total_minutes} 分钟以上。")
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="切片质量检查脚本")
    parser.add_argument("-i", "--input", type=str, default=DEFAULT_SLICES_DIR, help=f"输入切片目录（默认：{DEFAULT_SLICES_DIR}）")
    parser.add_argument("--min-duration", type=float, default=DEFAULT_MIN_DURATION, help=f"最短有效时长/s（默认：{DEFAULT_MIN_DURATION}）")
    parser.add_argument("--max-duration", type=float, default=DEFAULT_MAX_DURATION, help=f"最长有效时长/s（默认：{DEFAULT_MAX_DURATION}）")
    parser.add_argument("--min-count", type=int, default=DEFAULT_MIN_COUNT, help=f"最低片段数（默认：{DEFAULT_MIN_COUNT}）")
    parser.add_argument("--min-total-minutes", type=float, default=DEFAULT_MIN_TOTAL_MINUTES, help=f"最低总时长/分钟（默认：{DEFAULT_MIN_TOTAL_MINUTES}）")
    args = parser.parse_args()

    check_slices(
        slices_dir=args.input,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        min_count=args.min_count,
        min_total_minutes=args.min_total_minutes,
    )


if __name__ == "__main__":
    main()
