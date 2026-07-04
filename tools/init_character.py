#!/usr/bin/env python3
"""
角色目录结构初始化脚本

用法：
    python init_character.py yukimura --display-name 幸村精市 --source-language ja
"""

import argparse
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHARACTERS_BASE = PROJECT_ROOT / "projects" / "tennis_prince" / "characters"
CONFIG_CHARACTERS_DIR = PROJECT_ROOT / "config" / "characters"

DEFAULT_CHARACTER_CONFIG = {
    "name": "{name}",
    "display_name": "{display_name}",
    "source_language": "{source_language}",
    "target_language": "{target_language}",
    "translation": {
        "skip_translation": False
    },
    "assets": {
        "raw_dir": "projects/tennis_prince/characters/{name}/assets/raw/",
        "cleaned_dir": "projects/tennis_prince/characters/{name}/assets/cleaned/",
        "selected_dir": "projects/tennis_prince/characters/{name}/assets/selected/",
        "subset_dir": "projects/tennis_prince/characters/{name}/assets/selected/subset/"
    },
    "inference": {
        "engine": "fish-speech",
        "ref_audio": "projects/tennis_prince/characters/{name}/assets/selected/ref_002.wav",
        "ref_text": "テニスは楽しむものだよ",
        "fish_base_dir": "/path/to/fish-speech-1.5",
        "gptsovits_sovits_weights": "/path/to/GPT-SoVITS/logs/s2/{name}/{name}_e100_sXXXX.pth",
        "gptsovits_gpt_weights": "/path/to/GPT-SoVITS/logs/s1/{name}/{name}-e20.ckpt"
    },
    "remote": {
        "exp_prefix": "{name}"
    }
}


def init_character(name: str, display_name: str, source_language: str, target_language: str) -> Path:
    # 创建角色资产目录
    char_dir = CHARACTERS_BASE / name
    dirs = [
        char_dir / "assets" / "raw",
        char_dir / "assets" / "cleaned",
        char_dir / "assets" / "selected" / "subset",
        char_dir / "models",
        char_dir / "tests",
        char_dir / "log",
        char_dir / "final",
        char_dir / "workspace" / "slices",
        char_dir / "workspace" / "logs",
        char_dir / "workspace" / "infer" / "out",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        print(f"[创建] {d.relative_to(PROJECT_ROOT)}")

    # 创建角色配置文件（只包含覆盖项）
    CONFIG_CHARACTERS_DIR.mkdir(parents=True, exist_ok=True)
    config_path = CONFIG_CHARACTERS_DIR / f"{name}.json"

    def format_nested(obj):
        if isinstance(obj, dict):
            return {k: format_nested(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [format_nested(v) for v in obj]
        if isinstance(obj, str):
            return obj.format(
                name=name,
                display_name=display_name,
                source_language=source_language,
                target_language=target_language,
            )
        return obj

    config = format_nested(DEFAULT_CHARACTER_CONFIG)

    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    print(f"[创建] {config_path.relative_to(PROJECT_ROOT)}")

    # 创建角色 README
    readme_path = char_dir / "README.md"
    if not readme_path.exists():
        readme_path.write_text(
            f"# {display_name}（{name}）\n\n训练与测试记录待补充。\n",
            encoding="utf-8",
        )
        print(f"[创建] {readme_path.relative_to(PROJECT_ROOT)}")

    print(f"\n✅ 角色 '{display_name}' 初始化完成。")
    print(f"请将原始素材放入：{char_dir / 'assets' / 'raw'}")
    print(f"配置文件：{config_path}")
    print(f"然后运行：./scripts/run_train.sh {name}")
    return config_path


def main():
    parser = argparse.ArgumentParser(description="初始化角色目录结构")
    parser.add_argument("name", help="角色英文名/ID")
    parser.add_argument("--display-name", default="", help="角色显示名")
    parser.add_argument("--source-language", default="ja", help="素材原始语言（ja/zh/en）")
    parser.add_argument("--target-language", default="ja", help="目标合成语言（ja/zh/en）")
    args = parser.parse_args()

    display_name = args.display_name or args.name
    init_character(
        name=args.name,
        display_name=display_name,
        source_language=args.source_language,
        target_language=args.target_language,
    )


if __name__ == "__main__":
    main()
