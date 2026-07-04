#!/usr/bin/env python3
"""
同人文 → 有声书片段 pipeline

步骤：
1. 读取 manifest（中文分句，含旁白/克隆标记）
2. 翻译未提供日文的段落（SiliconFlow API）
3. 旁白：调用远程 Fish Speech API（默认音色）
4. 对话：调用远程 GPT-SoVITS（克隆音色）
5. 下载各段音频到本地
6. 拼接（段间 0.5s 静音）
7. 输出最终 wav、翻译文本、元信息

用法：
    python pipeline/novel_to_audio.py \
        --character ryoma \
        --manifest projects/tennis_prince/tests/novel_segments/story_01_manifest.json \
        --output projects/tennis_prince/characters/ryoma/final/test_story_01.wav
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import numpy as np
import paramiko

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_character_config(character: str) -> dict:
    cfg_path = PROJECT_ROOT / "config" / "characters" / f"{character}.json"
    return load_json(cfg_path)


def load_env():
    """加载 .env 文件（如果存在），但不覆盖已有环境变量。"""
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key and os.environ.get(key) is None:
                os.environ[key] = value.strip().strip('"').strip("'")


def get_ssh_creds(args) -> tuple:
    load_env()
    host = args.remote_host or os.environ.get("AUTODL_HOST", "connect.westd.seetacloud.com")
    port = int(args.remote_port or os.environ.get("AUTODL_PORT", "36315"))
    password = args.remote_password or os.environ.get("AUTODL_PASSWORD")
    if not password and args.remote_password_file:
        password = Path(args.remote_password_file).read_text().strip()
    if not password:
        raise RuntimeError("缺少远程 SSH 密码，请通过 --remote-password、--remote-password-file 或 AUTODL_PASSWORD 环境变量提供")
    return host, port, password


def ssh_connect(host: str, port: int, password: str) -> paramiko.SSHClient:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=host, port=port, username="root", password=password, timeout=30)
    return client


def run_remote(client: paramiko.SSHClient, cmd: str, timeout: int = 300) -> str:
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="replace")
    err = stderr.read().decode("utf-8", errors="replace")
    if exit_code != 0:
        raise RuntimeError(f"远程命令失败 (exit={exit_code}):\n{cmd}\nSTDOUT:\n{out}\nSTDERR:\n{err}")
    if err.strip():
        out += "\n" + err.strip()
    return out


def sftp_put(client: paramiko.SSHClient, local: Path, remote: str):
    with client.open_sftp() as sftp:
        sftp.put(str(local), remote)


def sftp_get(client: paramiko.SSHClient, remote: str, local: Path):
    local.parent.mkdir(parents=True, exist_ok=True)
    with client.open_sftp() as sftp:
        sftp.get(remote, str(local))


def translate_text(text: str, api_key: Optional[str] = None) -> str:
    """使用 SiliconFlow API 将中文翻译为自然日语（适合配音）。"""
    if not api_key:
        load_env()
        api_key = os.environ.get("SILICONFLOW_API_KEY")
    if not api_key:
        raise RuntimeError("缺少 SILICONFLOW_API_KEY，无法翻译。请设置 .env 或在 manifest 中直接提供 ja_text。")

    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError("请安装 openai 包：pip install openai")

    client = OpenAI(api_key=api_key, base_url="https://api.siliconflow.cn/v1")
    resp = client.chat.completions.create(
        model="deepseek-ai/DeepSeek-V2.5",
        messages=[
            {
                "role": "system",
                "content": "你将中文小说/同人文翻译成日语。要求：1) 适合日语配音朗读；2) 保留原意和语气；3) 不要添加解释；4) 只输出翻译后的日文。",
            },
            {"role": "user", "content": text},
        ],
        temperature=0.6,
    )
    return resp.choices[0].message.content.strip()


def ensure_ref_audio_trimmed(client: paramiko.SSHClient, cfg: dict) -> str:
    """如果配置中指定了 ref_audio_trim_start，在远程生成裁剪后的参考音频。"""
    ref_audio = cfg["inference"]["ref_audio"]
    trim_start = cfg["inference"].get("ref_audio_trim_start", 0.0)
    if trim_start <= 0:
        return ref_audio

    # 支持项目相对路径转换为远程绝对路径（远程根目录为 /root）
    if ref_audio.startswith("projects/"):
        # 假设项目目录与本地结构一致，远程通过 SFTP 上传
        remote_ref = f"/tmp/{Path(ref_audio).name}"
    else:
        remote_ref = ref_audio

    remote_trim = f"/tmp/{Path(remote_ref).stem}_trim{int(trim_start*1000):03d}{Path(remote_ref).suffix}"
    # 检查是否已存在
    out = run_remote(client, f"test -f {remote_trim} && echo EXISTS || echo MISSING")
    if "EXISTS" not in out:
        run_remote(
            client,
            f"ffmpeg -y -i {remote_ref} -ss {trim_start} -c copy {remote_trim}",
            timeout=60,
        )
    return remote_trim


def generate_fish_speech(
    client: paramiko.SSHClient,
    text: str,
    output_remote: str,
    seed: int = 42,
):
    """调用远程 Fish Speech API 生成默认音色旁白。"""
    cmd = (
        f"/root/miniconda3/bin/python /tmp/call_fish_tts.py "
        f"--url http://127.0.0.1:8080/v1/tts "
        f"--text {shlex_quote(text)} "
        f"--output {shlex_quote(output_remote)} "
        f"--seed {seed}"
    )
    run_remote(client, cmd, timeout=180)


def generate_gptsovits(
    client: paramiko.SSHClient,
    text: str,
    output_remote_dir: str,
    cfg: dict,
    filename: str,
):
    """调用远程 GPT-SoVITS 生成克隆音色对话。"""
    inference_cfg = cfg["inference"]
    ref_audio_remote = ensure_ref_audio_trimmed(client, cfg)

    remote_infer_script = "/tmp/character_infer/remote_infer_gptsovits.py"
    # 每次都覆盖，确保远程脚本与本地一致
    sftp_put(client, PROJECT_ROOT / "pipeline" / "remote_infer_gptsovits.py", remote_infer_script)

    segment_cfg = {
        "ref_audio": ref_audio_remote,
        "ref_text": inference_cfg["ref_text"],
        "ref_language": "ja",
        "target_language": "ja",
        "sovits_weights": inference_cfg.get("gptsovits_sovits_weights"),
        "gpt_weights": inference_cfg.get("gptsovits_gpt_weights"),
        "bert_base_path": "/root/GPT-SoVITS/GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large",
        "cnhuhbert_base_path": "/root/GPT-SoVITS/GPT_SoVITS/pretrained_models/chinese-hubert-base",
        "version": "v2",
        "speed": 1.0,
        "top_k": 15,
        "top_p": 1.0,
        "temperature": 1.0,
        "text_split_method": "cut0",
        "seed": 42,
        "segments": [{"id": 1, "text": text, "output_name": filename}],
    }

    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(segment_cfg, tmp, ensure_ascii=False, indent=2)
    tmp.close()
    remote_cfg = f"/tmp/character_infer/{filename}.json"
    run_remote(client, "mkdir -p /tmp/character_infer")
    sftp_put(client, Path(tmp.name), remote_cfg)
    os.unlink(tmp.name)

    output_dir = f"/tmp/character_infer/out_{filename}"
    run_remote(
        client,
        f"cd /root/GPT-SoVITS && /root/miniconda3/bin/python {remote_infer_script} "
        f"--config {remote_cfg} --output {output_dir}",
        timeout=300,
    )
    return f"{output_dir}/{filename}"


def shlex_quote(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def resample_wav(input_path: Path, output_path: Path, target_sr: int = 44100):
    """使用 ffmpeg 将 wav 重采样为指定采样率、单声道、16bit。"""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-ar",
            str(target_sr),
            "-ac",
            "1",
            "-sample_fmt",
            "s16",
            str(output_path),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def concat_wav_files(paths: List[Path], output: Path, silence_sec: float = 0.5, target_sr: int = 44100):
    """拼接多个 wav 文件，段间插入 silence_sec 秒静音；自动统一采样率。"""
    output.parent.mkdir(parents=True, exist_ok=True)
    segments = []
    sample_rate = target_sr
    with tempfile.TemporaryDirectory() as tmpdir:
        for i, p in enumerate(paths):
            with wave.open(str(p), "rb") as f:
                needs_resample = f.getframerate() != sample_rate or f.getnchannels() != 1
            if needs_resample:
                resampled = Path(tmpdir) / f"{i:03d}_resampled.wav"
                resample_wav(p, resampled, target_sr)
                p = resampled
            with wave.open(str(p), "rb") as f:
                n = f.getnframes()
                data = f.readframes(n)
                seg = np.frombuffer(data, dtype=np.int16).copy()
                segments.append(seg)

    silence = np.zeros(int(sample_rate * silence_sec), dtype=np.int16)
    mixed = []
    for i, seg in enumerate(segments):
        mixed.append(seg)
        if i < len(segments) - 1:
            mixed.append(silence)

    final = np.concatenate(mixed)
    with wave.open(str(output), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(sample_rate)
        f.writeframes(final.tobytes())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--character", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--silence", type=float, default=0.5)
    parser.add_argument("--remote-host")
    parser.add_argument("--remote-port")
    parser.add_argument("--remote-password")
    parser.add_argument("--remote-password-file")
    args = parser.parse_args()

    char_cfg = load_character_config(args.character)
    manifest = load_json(Path(args.manifest))
    output_path = Path(args.output).resolve()
    final_dir = output_path.parent
    segments_dir = final_dir / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)

    # 上传本地参考音频到远程 /tmp（如果路径是项目相对路径）
    host, port, password = get_ssh_creds(args)
    client = ssh_connect(host, port, password)
    print(f"已连接远程: {host}:{port}")

    ref_audio_local = Path(char_cfg["inference"]["ref_audio"])
    if not ref_audio_local.is_absolute():
        ref_audio_local = PROJECT_ROOT / ref_audio_local
    remote_ref = f"/tmp/{ref_audio_local.name}"
    sftp_put(client, ref_audio_local, remote_ref)
    # 临时修改配置中的 ref_audio 为远程绝对路径
    char_cfg["inference"]["ref_audio"] = remote_ref

    # 每次都覆盖，确保远程 Fish Speech 调用脚本与本地一致
    sftp_put(client, PROJECT_ROOT / "call_fish_tts.py", "/tmp/call_fish_tts.py")

    translated_segments = []
    generated_files = []
    story_id = Path(args.output).stem

    for seg in manifest.get("segments", []):
        seg_id = seg["id"]
        seg_type = seg["type"]
        text_zh = seg["text"]
        text_ja = seg.get("ja_text") or translate_text(text_zh)

        filename = f"{story_id}_seg{seg_id:02d}_{seg_type}"
        remote_out = f"/tmp/{filename}"
        local_wav = segments_dir / f"{filename}.wav"

        print(f"\n[Segment {seg_id}] {seg_type}: {text_ja[:40]}...")
        if seg_type == "narration":
            generate_fish_speech(client, text_ja, remote_out)
        elif seg_type == "clone":
            remote_out = generate_gptsovits(client, text_ja, "/tmp/character_infer", char_cfg, filename)
        else:
            raise ValueError(f"未知 segment 类型: {seg_type}")

        sftp_get(client, f"{remote_out}.wav", local_wav)
        generated_files.append(local_wav)
        translated_segments.append({
            "id": seg_id,
            "type": seg_type,
            "text_zh": text_zh,
            "text_ja": text_ja,
            "audio": str(local_wav.relative_to(PROJECT_ROOT)),
        })
        print(f"  -> {local_wav}")

    # 拼接
    print("\n拼接音频...")
    concat_wav_files(generated_files, output_path, silence_sec=args.silence)

    # 获取总时长
    with wave.open(str(output_path), "rb") as f:
        duration = f.getnframes() / f.getframerate()

    # 保存翻译文本
    translation_path = final_dir / f"{story_id}_translations.json"
    save_json(translation_path, {
        "story_id": story_id,
        "character": args.character,
        "segments": translated_segments,
        "created_at": datetime.utcnow().isoformat() + "Z",
    })

    # 保存元信息
    meta_path = final_dir / f"{story_id}_meta.json"
    save_json(meta_path, {
        "story_id": story_id,
        "character": args.character,
        "display_name": char_cfg.get("display_name"),
        "output": str(output_path.relative_to(PROJECT_ROOT)),
        "duration_seconds": round(duration, 3),
        "segments": [str(p.relative_to(PROJECT_ROOT)) for p in generated_files],
        "silence_seconds": args.silence,
        "created_at": datetime.utcnow().isoformat() + "Z",
    })

    client.close()
    print(f"\n完成：{output_path}")
    print(f"总时长：{duration:.2f}s")
    print(f"翻译文本：{translation_path}")
    print(f"元信息：{meta_path}")


if __name__ == "__main__":
    main()
