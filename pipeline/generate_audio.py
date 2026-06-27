#!/usr/bin/env python3
"""
音频生成模块

支持引擎：
- fish-speech：通过 SSH 在远程 AutoDL 调用 Fish Speech v1.5 推理
- gpt-sovits-v3：通过 SSH 在远程 AutoDL 调用 GPT-SoVITS v3 推理

配置来源：config/global.json + config/characters/{name}.json
"""

import json
import shutil
import tarfile
import tempfile
from pathlib import Path

from pipeline.config_loader import get_inference_ref_path, resolve_path
from pipeline.remote_runner import RemoteRunner


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PIPELINE_DIR = PROJECT_ROOT / "pipeline"


def _prepare_infer_workspace(config: dict) -> Path:
    name = config["name"]
    ws = resolve_path(config["assets"]["raw_dir"]).parent.parent / "workspace" / "infer"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "out").mkdir(parents=True, exist_ok=True)
    return ws


def generate_audio(
    segments: list[tuple[int, str]],
    config: dict,
    progress_callback=None,
) -> list[Path]:
    """
    为每个文本段生成音频。

    Args:
        segments: [(seg_id, text), ...]
        config: 合并后的角色配置
        progress_callback: 可选回调 (current, total)

    Returns:
        本地音频文件路径列表
    """
    name = config["name"]
    inference_cfg = config.get("inference", {})
    engine = inference_cfg.get("engine", "fish-speech")

    ref_audio_local = get_inference_ref_path(config)
    if not ref_audio_local.exists():
        raise FileNotFoundError(f"参考音频不存在：{ref_audio_local}")

    ref_text = inference_cfg.get("ref_text", "")
    if not ref_text:
        raise ValueError("配置中缺少 inference.ref_text")

    ws = _prepare_infer_workspace(config)
    remote_ws = f"/tmp/{name}_infer"

    # 构建 segments.json
    segments_json = {
        "ref_audio": f"{remote_ws}/ref.wav",
        "ref_text": ref_text,
        "ref_language": config.get("source_language", "ja"),
        "target_language": config.get("target_language", "ja"),
        "speed": inference_cfg.get("speed", config.get("audio", {}).get("speed", 1.0)),
        "temperature": inference_cfg.get("temperature", config.get("audio", {}).get("temperature", 0.7)),
        "top_p": inference_cfg.get("top_p", config.get("audio", {}).get("top_p", 0.7)),
        "top_k": inference_cfg.get("top_k", config.get("audio", {}).get("top_k", 20)),
        "segments": [{"id": sid, "text": text} for sid, text in segments],
    }

    if engine == "gpt-sovits-v3":
        segments_json.update({
            "sovits_weights": inference_cfg.get("gptsovits_sovits_weights", ""),
            "gpt_weights": inference_cfg.get("gptsovits_gpt_weights", ""),
            "bert_pretrained": config.get("remote", {}).get("base_dir", "/root/GPT-SoVITS")
                           + "/GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large",
            "cnhubert_pretrained": config.get("remote", {}).get("base_dir", "/root/GPT-SoVITS")
                               + "/GPT_SoVITS/pretrained_models/chinese-hubert-base",
        })
        remote_script_name = "remote_infer_gptsovits.py"
        remote_base = config.get("remote", {}).get("base_dir", "/root/GPT-SoVITS")
    elif engine == "fish-speech":
        segments_json["base_dir"] = inference_cfg.get("fish_base_dir", "/root/fish-speech-1.5")
        remote_script_name = "remote_infer_fishspeech.py"
        remote_base = inference_cfg.get("fish_base_dir", "/root/fish-speech-1.5")
    else:
        raise ValueError(f"不支持的推理引擎：{engine}")

    if engine == "gpt-sovits-v3" and (
        not segments_json.get("sovits_weights") or not segments_json.get("gpt_weights")
    ):
        raise ValueError(
            "使用 gpt-sovits-v3 引擎时，请在角色配置的 inference 中填写 "
            "gptsovits_sovits_weights 和 gptsovits_gpt_weights"
        )

    segments_json_path = ws / "segments.json"
    with open(segments_json_path, "w", encoding="utf-8") as f:
        json.dump(segments_json, f, ensure_ascii=False, indent=2)

    runner = RemoteRunner(config)
    runner.ensure_remote_dir(remote_ws)

    # 上传参考音频
    runner.upload(ref_audio_local, f"{remote_ws}/ref.wav")
    # 上传 segments.json
    runner.upload(segments_json_path, f"{remote_ws}/segments.json")
    # 上传推理脚本
    infer_script_local = PIPELINE_DIR / remote_script_name
    runner.upload(infer_script_local, f"{remote_ws}/{remote_script_name}")

    # 执行远程推理
    remote_cmd = (
        f"cd {remote_base} && "
        f"{runner.python} {remote_ws}/{remote_script_name} "
        f"--config {remote_ws}/segments.json "
        f"--output {remote_ws}/out/"
    )
    print(f"[远程推理] 引擎：{engine}")
    print(runner.run_remote(remote_cmd))

    # 下载结果
    out_dir = ws / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 先打包再下载，避免逐文件 scp
    runner.run_remote(f"cd {remote_ws}/out && tar -czf ../out.tar.gz *.wav")
    tar_local = ws / "out.tar.gz"
    runner.download(f"{remote_ws}/out.tar.gz", tar_local)

    with tarfile.open(tar_local, "r:gz") as tar:
        tar.extractall(out_dir)

    # 收集输出文件
    output_files = sorted(out_dir.glob("*.wav"))
    if len(output_files) != len(segments):
        print(f"警告：期望 {len(segments)} 个音频，实际得到 {len(output_files)} 个")

    return output_files


if __name__ == "__main__":
    import sys
    from pipeline.config_loader import load_config

    if len(sys.argv) < 3:
        print("用法：python pipeline/generate_audio.py <character> '<日文文本>'")
        sys.exit(1)

    cfg = load_config(sys.argv[1])
    segs = [(1, sys.argv[2])]
    paths = generate_audio(segs, cfg)
    print("输出：", paths)
