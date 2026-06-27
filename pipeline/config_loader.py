#!/usr/bin/env python3
"""
配置加载器

规则：
1. 加载 config/global.json 作为全局默认
2. 加载 config/characters/{name}.json 作为角色覆盖
3. 深度合并：角色配置中的同名键覆盖全局，未覆盖的键使用全局默认值
"""

import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
GLOBAL_CONFIG = CONFIG_DIR / "global.json"
CHARACTER_CONFIG_DIR = CONFIG_DIR / "characters"


def deep_merge(base: dict, override: dict) -> dict:
    """深度合并两个字典，override 覆盖 base 的同名键"""
    result = {}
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


def load_global_config() -> dict:
    if not GLOBAL_CONFIG.exists():
        raise FileNotFoundError(f"全局配置文件不存在：{GLOBAL_CONFIG}")
    with open(GLOBAL_CONFIG, "r", encoding="utf-8") as f:
        return json.load(f)


def load_character_config(character: str) -> dict:
    char_file = CHARACTER_CONFIG_DIR / f"{character}.json"
    if not char_file.exists():
        raise FileNotFoundError(
            f"角色配置文件不存在：{char_file}\n"
            f"请先运行：python init_character.py {character} --display-name <显示名>"
        )
    with open(char_file, "r", encoding="utf-8") as f:
        return json.load(f)


def load_config(character: str) -> dict:
    """
    加载配置，优先级：角色 > 全局
    """
    global_cfg = load_global_config()
    char_cfg = load_character_config(character)
    merged = deep_merge(global_cfg, char_cfg)
    merged["_source"] = {
        "global": str(GLOBAL_CONFIG),
        "character": str(CHARACTER_CONFIG_DIR / f"{character}.json"),
    }
    return merged


def resolve_path(path: str | Path) -> Path:
    """将相对路径解析为相对于项目根目录的绝对路径"""
    p = Path(path)
    if p.is_absolute():
        return p
    return PROJECT_ROOT / p


def get_asset_path(config: dict, key: str) -> Path:
    """解析角色资产目录路径"""
    return resolve_path(config["assets"][key])


def get_inference_ref_path(config: dict) -> Path:
    """解析参考音频路径"""
    return resolve_path(config["inference"]["ref_audio"])


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法：python pipeline/config_loader.py <character>")
        sys.exit(1)

    cfg = load_config(sys.argv[1])
    print(json.dumps(cfg, ensure_ascii=False, indent=2))
