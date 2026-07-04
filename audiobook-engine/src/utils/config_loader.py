"""配置加载与解析工具。

支持 YAML 配置文件、环境变量插值（${VAR}）以及深度合并。
"""

import os
import re
from pathlib import Path
from typing import Any

import yaml


def _get_project_root() -> Path:
    """返回项目根目录（audiobook-engine/）。"""
    return Path(__file__).resolve().parents[2]


PROJECT_ROOT = _get_project_root()


def _resolve_env_vars(value: Any) -> Any:
    """递归解析字符串中的 ${VAR} 环境变量占位符。"""
    pattern = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

    def replace(s: str) -> str:
        def repl(match: re.Match) -> str:
            var_name = match.group(1)
            env_value = os.environ.get(var_name)
            if env_value is None:
                raise ValueError(f"配置中引用的环境变量未设置：{var_name}")
            return env_value

        return pattern.sub(repl, s)

    if isinstance(value, str):
        return replace(value)
    if isinstance(value, dict):
        return {k: _resolve_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_env_vars(v) for v in value]
    return value


def deep_merge(base: dict, override: dict) -> dict:
    """深度合并两个字典，override 覆盖 base 的同名键。"""
    result: dict = {}
    for key in base.keys() | override.keys():
        if key in base and key in override:
            if isinstance(base[key], dict) and isinstance(override[key], dict):
                result[key] = deep_merge(base[key], override[key])
            else:
                result[key] = override[key]
        elif key in override:
            result[key] = override[key]
        else:
            result[key] = base[key]
    return result


def load_yaml(path: Path | str) -> dict:
    """加载 YAML 文件并解析环境变量。"""
    path = Path(path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在：{path}")
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return _resolve_env_vars(data)


def load_pipeline_config(config_path: Path | str = "config/pipeline.yaml") -> dict:
    """加载全局 pipeline 配置。"""
    return load_yaml(config_path)


def load_story_config(story_id: str) -> dict:
    """加载故事配置（优先读取 stories/{story_id}/story.yaml，否则使用默认模板）。"""
    story_path = PROJECT_ROOT / "stories" / story_id / "story.yaml"
    default_path = PROJECT_ROOT / "config" / "story_templates" / "default.yaml"

    if story_path.exists():
        story_cfg = load_yaml(story_path)
    else:
        story_cfg = {}

    default_cfg = load_yaml(default_path)
    merged = deep_merge(default_cfg, story_cfg)
    merged.setdefault("story", {}).setdefault("id", story_id)
    return merged


def resolve_path(path: Path | str) -> Path:
    """将相对路径解析为项目根目录下的绝对路径。"""
    p = Path(path)
    if p.is_absolute():
        return p
    return PROJECT_ROOT / p
