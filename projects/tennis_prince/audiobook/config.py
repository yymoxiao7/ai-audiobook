"""配置加载与路径解析。"""

import os
from pathlib import Path
from typing import Any

import yaml


def load_config(config_path: Path | str | None = None, repo_root: Path | None = None) -> dict[str, Any]:
    """
    加载 config.yaml 并将所有相对路径解析为绝对路径。

    Args:
        config_path: 配置文件路径，默认 repo_root/config.yaml
        repo_root: 仓库根目录，默认从本文件向上回溯 3 层
                   (projects/tennis_prince/audiobook -> 仓库根)

    Returns:
        配置字典，所有 `*_dir` / `*_file` / `*_path` 类键都已解析为 Path
    """
    if repo_root is None:
        repo_root = Path(__file__).resolve().parents[3]
    if config_path is None:
        config_path = repo_root / "config.yaml"
    else:
        config_path = Path(config_path)

    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在：{config_path}")

    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    cfg["_repo_root"] = repo_root
    cfg["_config_path"] = config_path

    # 解析所有相对路径为绝对路径
    path_keys = [
        ("project", "root"),
        ("project", "output"),
        ("project", "picture"),
        ("input", "text"),
        ("output", "video"),
        ("output", "mixed_audio"),
        ("output", "mapping"),
        ("output", "timeline"),
        ("output", "runs"),
        ("assets", "audio_assets"),
        ("assets", "characters"),
        ("translation", "terms_file"),
        ("tts", "existing_dir"),
        ("tts", "gpt_sovits", "characters", "ryoma", "model_dir"),
        ("tts", "gpt_sovits", "characters", "ryoma", "ref_audio"),
        ("tts", "gpt_sovits", "characters", "yukimura", "model_dir"),
        ("tts", "gpt_sovits", "characters", "yukimura", "ref_audio"),
    ]

    for keys in path_keys:
        _resolve_path(cfg, keys, repo_root)

    # API Key 从环境变量读取
    api_key_env = cfg.get("translation", {}).get("api_key_env", "SILICONFLOW_API_KEY")
    cfg["translation"]["_api_key"] = os.environ.get(api_key_env)

    return cfg


def _resolve_path(cfg: dict[str, Any], keys: tuple[str, ...], repo_root: Path) -> None:
    """递归解析配置中的路径键。"""
    node = cfg
    for key in keys[:-1]:
        if not isinstance(node, dict) or key not in node:
            return
        node = node[key]
    last = keys[-1]
    if not isinstance(node, dict) or last not in node or node[last] is None:
        return
    value = node[last]
    if isinstance(value, str) and value:
        p = Path(value)
        if not p.is_absolute():
            p = repo_root / p
        node[last] = p.resolve()
