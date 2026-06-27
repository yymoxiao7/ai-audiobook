#!/usr/bin/env python3
"""
远程 Fish Speech v1.5 推理脚本

此脚本设计在 AutoDL 远程环境执行，路径：/root/fish-speech-1.5
调用方式：
    python /tmp/character_infer/remote_infer_fishspeech.py \
        --config /tmp/character_infer/segments.json \
        --output /tmp/character_infer/out/

segments.json 格式：
{
  "ref_audio": "/tmp/character_infer/ref.wav",
  "ref_text": "まだまだだね",
  "base_dir": "/root/fish-speech-1.5",
  "speed": 1.0,
  "temperature": 0.7,
  "top_p": 0.7,
  "top_k": 20,
  "segments": [
    {"id": 1, "text": "まだまだだね。"},
    {"id": 2, "text": "今日の準備運動はここまでだ。"}
  ]
}
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_cmd(cmd: list[str], cwd: Path) -> None:
    result = subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)


def infer(cfg: dict, output_dir: Path):
    base_dir = Path(cfg.get("base_dir", "/root/fish-speech-1.5"))
    python = sys.executable
    ref_audio = cfg["ref_audio"]
    ref_text = cfg["ref_text"]
    checkpoint_dir = base_dir / "checkpoints" / "fish-speech-1.5"
    generator_ckpt = checkpoint_dir / "firefly-gan-vq-fsq-8x1024-21hz-generator.pth"

    output_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = output_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: 提取参考音频 VQ tokens
    fake_npy = tmp_dir / "fake.npy"
    run_cmd([
        python, "tools/vqgan/inference.py",
        "-i", ref_audio,
        "--checkpoint-path", str(generator_ckpt),
    ], base_dir)
    shutil.copy2(base_dir / "fake.npy", fake_npy)

    for seg in cfg["segments"]:
        seg_id = seg["id"]
        text = seg["text"]
        seg_output = output_dir / f"{seg_id:03d}.wav"

        # Step 2: 生成语义 token
        run_cmd([
            python, "tools/llama/generate.py",
            "--text", text,
            "--prompt-text", ref_text,
            "--prompt-tokens", str(fake_npy),
            "--checkpoint-path", str(checkpoint_dir),
            "--device", "cuda",
            "--num-samples", "1",
            "--temperature", str(cfg.get("temperature", 0.7)),
            "--top-p", str(cfg.get("top_p", 0.7)),
            "--top-k", str(cfg.get("top_k", 20)),
        ], base_dir)
        codes_npy = base_dir / "codes_0.npy"

        # Step 3: 解码为音频
        run_cmd([
            python, "tools/vqgan/inference.py",
            "-i", str(codes_npy),
            "--checkpoint-path", str(generator_ckpt),
        ], base_dir)

        fake_wav = base_dir / "fake.wav"
        shutil.move(str(fake_wav), str(seg_output))
        print(f"[成功] {seg_output}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    cfg = load_config(args.config)
    output_dir = Path(args.output)
    infer(cfg, output_dir)
    print("推理完成")


if __name__ == "__main__":
    main()
