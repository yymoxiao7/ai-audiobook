#!/usr/bin/env python3
"""
本地切片 BGM 分离脚本
- 对输入目录下所有 wav 运行 demucs --two-stems=vocals
- 将人声保存到输出目录/<name>.wav
- 根据 no_vocals 能量判断是否有 BGM
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys
from pathlib import Path

from pydub import AudioSegment
import certifi

# 解决 macOS urllib SSL 证书问题
os.environ.setdefault("SSL_CERT_FILE", certifi.where())

DEFAULT_SLICES_DIR = "slices"
DEFAULT_CLEANED_DIR = "cleaned"
DEFAULT_BGM_RATIO_THRESHOLD = 0.10
DEFAULT_BGM_DBFS_THRESHOLD = -40.0


def rms_dbfs(audio: AudioSegment) -> float:
    return audio.rms if audio.rms > 0 else 1e-10


def dbfs_from_rms(rms: float) -> float:
    # pydub 参考最大振幅为 32768（16-bit）
    import math
    return 20 * math.log10(rms / 32768.0) if rms > 0 else -999.0


def run_demucs(wav_path: Path, output_dir: Path) -> Path:
    """运行 demucs，返回 vocals.wav 路径"""
    name = wav_path.stem
    demucs_out = output_dir / "htdemucs"
    vocals_path = demucs_out / name / "vocals.wav"
    if vocals_path.exists():
        return vocals_path
    print(f"[demucs] 处理 {wav_path.name} ...")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "demucs",
            "--two-stems=vocals",
            "-o",
            str(output_dir),
            str(wav_path),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode != 0:
        print(result.stdout)
        raise subprocess.CalledProcessError(
            result.returncode, result.args, output=result.stdout
        )
    return vocals_path


def clean_slices(
    slices_dir: str,
    cleaned_dir: str,
    bgm_ratio_threshold: float = DEFAULT_BGM_RATIO_THRESHOLD,
    bgm_dbfs_threshold: float = DEFAULT_BGM_DBFS_THRESHOLD,
) -> None:
    slc_dir = Path(slices_dir)
    cln_dir = Path(cleaned_dir)

    if not slc_dir.exists():
        print(f"[错误] {slices_dir}/ 不存在")
        return

    cln_dir.mkdir(parents=True, exist_ok=True)

    slice_files = sorted(slc_dir.glob("*.wav"))
    print(f"发现 {len(slice_files)} 个切片，开始分离人声...\n")

    results = []
    total_orig_dur = 0.0
    total_clean_dur = 0.0

    for wav_path in slice_files:
        name = wav_path.stem
        # 原始音频信息
        orig_audio = AudioSegment.from_wav(str(wav_path))
        orig_dur = len(orig_audio) / 1000.0
        total_orig_dur += orig_dur

        # demucs 分离
        vocals_path = run_demucs(wav_path, cln_dir)
        clean_path = cln_dir / f"{name}.wav"
        shutil.copy2(vocals_path, clean_path)

        clean_audio = AudioSegment.from_wav(str(clean_path))
        total_clean_dur += len(clean_audio) / 1000.0

        # 读取伴奏以判断 BGM
        no_vocals_path = cln_dir / "htdemucs" / name / "no_vocals.wav"
        if no_vocals_path.exists():
            nv_audio = AudioSegment.from_wav(str(no_vocals_path))
            nv_rms = rms_dbfs(nv_audio)
            orig_rms = rms_dbfs(orig_audio)
            ratio = nv_rms / orig_rms if orig_rms > 0 else 0.0
            nv_dbfs = dbfs_from_rms(nv_rms)
            has_bgm = ratio >= bgm_ratio_threshold and nv_dbfs >= bgm_dbfs_threshold
        else:
            nv_rms = 0.0
            ratio = 0.0
            nv_dbfs = -999.0
            has_bgm = False

        status = "有BGM" if has_bgm else "原生/无明显BGM"
        results.append(
            {
                "file": wav_path.name,
                "duration_sec": round(orig_dur, 2),
                "status": status,
                "no_vocals_dbfs": round(nv_dbfs, 2),
                "no_vocals_ratio": round(ratio, 4),
            }
        )
        print(
            f"  {name}: {orig_dur:.2f}s -> {status} "
            f"(伴奏 {nv_dbfs:.1f} dBFS, 占比 {ratio:.1%})"
        )

    # 写 CSV 报告
    report_path = cln_dir / "clean_report.csv"
    with open(report_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["file", "duration_sec", "status", "no_vocals_dbfs", "no_vocals_ratio"],
        )
        writer.writeheader()
        writer.writerows(results)

    bgm_files = [r["file"] for r in results if r["status"] == "有BGM"]
    native_files = [r["file"] for r in results if r["status"] != "有BGM"]

    summary = f"""本地切片清洗报告
================
总切片数：{len(slice_files)}
原始总时长：{int(total_orig_dur // 60)}分{total_orig_dur % 60:.2f}秒 ({total_orig_dur:.2f}秒)
清洗后人声总时长：{int(total_clean_dur // 60)}分{total_clean_dur % 60:.2f}秒 ({total_clean_dur:.2f}秒)

有BGM嫌疑（已处理）：{len(bgm_files)} 个
{', '.join(bgm_files) if bgm_files else '无'}

原生/无明显BGM：{len(native_files)} 个
{', '.join(native_files) if native_files else '无'}

清洗后人声保存在：{cln_dir}/
详细报告：{report_path}
"""
    summary_path = cln_dir / "clean_summary.txt"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(summary)

    print("\n" + summary)


def main():
    parser = argparse.ArgumentParser(description="本地切片 BGM 分离脚本")
    parser.add_argument("-i", "--input", type=str, default=DEFAULT_SLICES_DIR, help=f"输入切片目录（默认：{DEFAULT_SLICES_DIR}）")
    parser.add_argument("-o", "--output", type=str, default=DEFAULT_CLEANED_DIR, help=f"输出清洗目录（默认：{DEFAULT_CLEANED_DIR}）")
    parser.add_argument("--bgm-ratio", type=float, default=DEFAULT_BGM_RATIO_THRESHOLD, help=f"伴奏能量占比阈值（默认：{DEFAULT_BGM_RATIO_THRESHOLD}）")
    parser.add_argument("--bgm-dbfs", type=float, default=DEFAULT_BGM_DBFS_THRESHOLD, help=f"伴奏 dBFS 阈值（默认：{DEFAULT_BGM_DBFS_THRESHOLD}）")
    args = parser.parse_args()

    clean_slices(
        slices_dir=args.input,
        cleaned_dir=args.output,
        bgm_ratio_threshold=args.bgm_ratio,
        bgm_dbfs_threshold=args.bgm_dbfs,
    )


if __name__ == "__main__":
    main()
