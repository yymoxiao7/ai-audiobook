#!/usr/bin/env python3
"""
人工筛选辅助脚本

用法：
    # 根据文件列表复制选中切片
    python tools/select_by_list.py \
        -i projects/tennis_prince/characters/yukimura/assets/cleaned/ \
        -o projects/tennis_prince/characters/yukimura/assets/selected/ \
        -l selected_files.txt

    # 自动复制 analyze_stability_30.py 生成的 cleaned_best_selected.txt
    python tools/select_by_list.py \
        -i cleaned/ \
        -o cleaned_best/ \
        -l cleaned_best_selected.txt

列表文件格式：每行一个文件名（如 001.wav）
"""

import argparse
import shutil
from pathlib import Path


def select_by_list(input_dir: str, output_dir: str, list_path: str) -> None:
    src_dir = Path(input_dir)
    dst_dir = Path(output_dir)
    list_file = Path(list_path)

    if not src_dir.exists():
        raise FileNotFoundError(f"输入目录不存在：{src_dir}")
    if not list_file.exists():
        raise FileNotFoundError(f"列表文件不存在：{list_file}")

    dst_dir.mkdir(parents=True, exist_ok=True)

    with open(list_file, "r", encoding="utf-8") as f:
        names = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    copied = 0
    for name in names:
        src = src_dir / name
        if not src.exists():
            print(f"[跳过] 文件不存在：{src}")
            continue
        dst = dst_dir / name
        shutil.copy2(src, dst)
        copied += 1
        print(f"[复制] {src} -> {dst}")

    print(f"\n共选中 {len(names)} 个文件，成功复制 {copied} 个到 {dst_dir}/")


def main():
    parser = argparse.ArgumentParser(description="按列表文件人工筛选切片")
    parser.add_argument("-i", "--input", required=True, help="输入切片目录")
    parser.add_argument("-o", "--output", required=True, help="输出精选目录")
    parser.add_argument("-l", "--list", required=True, help="包含选中文件名的列表文件")
    args = parser.parse_args()

    select_by_list(args.input, args.output, args.list)


if __name__ == "__main__":
    main()
