#!/usr/bin/env python3
"""
远程 GPT-SoVITS 推理脚本

此脚本设计在 AutoDL 远程环境执行，路径：/root/GPT-SoVITS
调用方式：
    python /tmp/character_infer/remote_infer_gptsovits.py \
        --config /tmp/character_infer/segments.json \
        --output /tmp/character_infer/out/ \
        --filename ryoma_20260627_210521_madamada_ref002_v2a_trim015

segments.json 格式：
{
  "ref_audio": "/tmp/character_infer/ref.wav",
  "ref_text": "まだまだだね",
  "ref_language": "ja",
  "target_language": "ja",
  "sovits_weights": "/path/to/yueqianlongma_ja_best_infer.pth",
  "gpt_weights": "/path/to/yueqianlongma_ja_best-e20.ckpt",
  "bert_base_path": "/root/GPT-SoVITS/GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large",
  "cnhuhbert_base_path": "/root/GPT-SoVITS/GPT_SoVITS/pretrained_models/chinese-hubert-base",
  "version": "v2",
  "speed": 1.0,
  "top_k": 15,
  "top_p": 1.0,
  "temperature": 1.0,
  "text_split_method": "cut0",
  "seed": 42,
  "segments": [
    {"id": 1, "text": "まだまだだね", "output_name": "ryoma_20260627_210521_madamada_ref002_v2a_trim015"}
  ]
}

文件名命名规范（由调用方传入）：
{character}_{timestamp}_{text}_{ref}_{version}_{params}.wav
例如：ryoma_20260627_210521_madamada_ref002_v2a_trim015.wav
参数缩写：trim015=裁剪0.15s, trim030=裁剪0.30s, lowk3=top_k=3, lowp7=top_p=0.7, temp06=temperature=0.6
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


def infer_with_tts_infer_pack(cfg: dict, output_dir: Path, default_filename: str = None):
    """使用 GPT_SoVITS.TTS_infer_pack.TTS 进行推理"""
    try:
        from GPT_SoVITS.TTS_infer_pack.TTS import TTS, TTS_Config
    except ImportError as e:
        raise RuntimeError(
            "无法导入 GPT_SoVITS.TTS_infer_pack.TTS，"
            "请确认远程 GPT-SoVITS 版本支持该模块。"
        ) from e

    sys.path.insert(0, "/root/GPT-SoVITS")

    # GPT-SoVITS TTS_Config 要求自定义配置放在 "custom" 键下，
    # 否则会被忽略并回退到默认 v2 配置。
    tts_config_dict = {
        "custom": {
            "device": cfg.get("device", "cuda"),
            "is_half": cfg.get("is_half", True),
            "version": cfg.get("version", "v2"),
            "t2s_weights_path": cfg["gpt_weights"],
            "vits_weights_path": cfg["sovits_weights"],
            "bert_base_path": cfg.get("bert_base_path"),
            "cnhuhbert_base_path": cfg.get("cnhuhbert_base_path"),
        }
    }
    tts_config = TTS_Config(tts_config_dict)
    tts_pipeline = TTS(tts_config)

    output_dir.mkdir(parents=True, exist_ok=True)
    ref_audio = cfg["ref_audio"]
    ref_language = cfg.get("ref_language", "ja")
    target_language = cfg.get("target_language", "ja")

    for seg in cfg["segments"]:
        seg_id = seg["id"]
        text = seg["text"]
        ref_text = seg.get("ref_text", cfg["ref_text"])
        filename = seg.get("output_name") or default_filename or f"{seg_id:03d}"
        output_path = output_dir / f"{filename}.wav"
        try:
            tts_pipeline.set_ref_audio(ref_audio)
            inputs = {
                "text": text,
                "text_lang": target_language,
                "ref_audio_path": ref_audio,
                "prompt_text": ref_text,
                "prompt_lang": ref_language,
                "top_k": cfg.get("top_k", 15),
                "top_p": cfg.get("top_p", 1.0),
                "temperature": cfg.get("temperature", 1.0),
                "text_split_method": cfg.get("text_split_method", "cut0"),
                "batch_size": cfg.get("batch_size", 1),
                "speed_factor": cfg.get("speed", 1.0),
                "fragment_interval": cfg.get("fragment_interval", 0.3),
                "seed": cfg.get("seed", 42),
                "parallel_infer": cfg.get("parallel_infer", True),
                "repetition_penalty": cfg.get("repetition_penalty", 1.35),
            }
            # TTS.run 返回的是生成器，逐段 yield (sr, wav)
            wav_result = None
            sr_result = None
            for sr, wav in tts_pipeline.run(inputs):
                sr_result = sr
                wav_result = wav

            if wav_result is None:
                raise RuntimeError("推理未返回任何音频数据")

            # TTS 返回的音频可能是 int16（已缩放）或 float32（[-1,1]），需要分别处理
            import scipy.io.wavfile as wavfile
            if wav_result.dtype == np.int16:
                wav_int16 = wav_result
            elif np.issubdtype(wav_result.dtype, np.floating):
                wav_int16 = (np.clip(wav_result, -1.0, 1.0) * 32767).astype(np.int16)
            else:
                wav_int16 = wav_result.astype(np.int16)
            wavfile.write(str(output_path), sr_result, wav_int16)
            print(f"[成功] {output_path}")
        except Exception as e:
            print(f"[失败] 段落 {seg_id}: {e}")
            traceback.print_exc()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--filename",
        default=None,
        help="输出文件名（不含扩展名）。若指定则覆盖默认的 001.wav；"
             "同时支持在 segments 中通过 output_name 字段为每个段落单独命名。",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    output_dir = Path(args.output)

    infer_with_tts_infer_pack(cfg, output_dir, default_filename=args.filename)
    print("推理完成")


if __name__ == "__main__":
    main()
