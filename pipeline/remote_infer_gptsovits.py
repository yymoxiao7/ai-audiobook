#!/usr/bin/env python3
"""
远程 GPT-SoVITS v3 推理脚本

此脚本设计在 AutoDL 远程环境执行，路径：/root/GPT-SoVITS
调用方式：
    python /tmp/character_infer/remote_infer_gptsovits.py \
        --config /tmp/character_infer/segments.json \
        --output /tmp/character_infer/out/

segments.json 格式：
{
  "ref_audio": "/tmp/character_infer/ref.wav",
  "ref_text": "まだまだだね",
  "ref_language": "ja",
  "target_language": "ja",
  "sovits_weights": "/root/GPT-SoVITS/logs/s2/ryoma/ryoma_eXX_sXXXX.pth",
  "gpt_weights": "/root/GPT-SoVITS/logs/s1/ryoma/ryoma-eXX.ckpt",
  "bert_pretrained": "/root/GPT-SoVITS/GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large",
  "cnhubert_pretrained": "/root/GPT-SoVITS/GPT_SoVITS/pretrained_models/chinese-hubert-base",
  "speed": 1.0,
  "top_k": 20,
  "top_p": 0.7,
  "temperature": 0.7,
  "segments": [
    {"id": 1, "text": "まだまだだね。"},
    {"id": 2, "text": "今日の準備運動はここまでだ。"}
  ]
}
"""

import argparse
import json
import sys
import traceback
from pathlib import Path

import numpy as np


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def infer_with_tts_infer_pack(cfg: dict, output_dir: Path):
    """使用 GPT_SoVITS.TTS_infer_pack.TTS 进行推理"""
    try:
        from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config
    except ImportError as e:
        raise RuntimeError(
            "无法导入 GPT_SoVITS.TTS_infer_pack.TTS，"
            "请确认远程 GPT-SoVITS 版本支持该模块。"
        ) from e

    tts_config = TTS_Config({
        "device": "cuda",
        "is_half": True,
        "t2s_weights_path": cfg["gpt_weights"],
        "vits_weights_path": cfg["sovits_weights"],
        "bert_pretrained_path": cfg.get("bert_pretrained"),
        "cnhubert_base_path": cfg.get("cnhubert_pretrained"),
    })
    tts_pipeline = TTS(tts_config)

    output_dir.mkdir(parents=True, exist_ok=True)
    ref_audio = cfg["ref_audio"]
    ref_text = cfg["ref_text"]
    ref_language = cfg.get("ref_language", "ja")
    target_language = cfg.get("target_language", "ja")

    for seg in cfg["segments"]:
        seg_id = seg["id"]
        text = seg["text"]
        output_path = output_dir / f"{seg_id:03d}.wav"
        try:
            # TTS.inference 返回 audio ndarray
            audio = tts_pipeline.inference(
                text=text,
                text_lang=target_language,
                ref_audio_path=ref_audio,
                prompt_text=ref_text,
                prompt_lang=ref_language,
                top_k=cfg.get("top_k", 20),
                top_p=cfg.get("top_p", 0.7),
                temperature=cfg.get("temperature", 0.7),
                speed=cfg.get("speed", 1.0),
            )
            # audio 可能是 (sr, ndarray) 或 ndarray
            if isinstance(audio, tuple):
                sr, wav = audio
            else:
                sr = 32000
                wav = audio

            # 保存为 wav
            import scipy.io.wavfile as wavfile
            wavfile.write(str(output_path), sr, (wav * 32767).astype(np.int16))
            print(f"[成功] {output_path}")
        except Exception as e:
            print(f"[失败] 段落 {seg_id}: {e}")
            traceback.print_exc()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    cfg = load_config(args.config)
    output_dir = Path(args.output)

    sys.path.insert(0, "/root/GPT-SoVITS")

    infer_with_tts_infer_pack(cfg, output_dir)
    print("推理完成")


if __name__ == "__main__":
    main()
