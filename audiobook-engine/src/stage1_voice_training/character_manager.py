"""角色模型管理模块。"""

import json
import logging
from pathlib import Path

from ..utils.config_loader import PROJECT_ROOT, resolve_path

logger = logging.getLogger(__name__)


class CharacterManager:
    """管理角色元数据、模型路径与参考音频。"""

    def __init__(self, characters_config: dict | None = None):
        """
        Args:
            characters_config: pipeline.yaml 中的 characters 配置字典。
        """
        self.characters_config = characters_config or {}

    def list_characters(self) -> list[str]:
        """返回所有已配置角色 ID。"""
        return list(self.characters_config.keys())

    def get_character(self, name: str) -> dict:
        """获取角色配置，若不存在则抛出 KeyError。"""
        if name not in self.characters_config:
            raise KeyError(f"未配置角色：{name}")
        char_cfg = dict(self.characters_config[name])
        char_cfg["id"] = name
        return char_cfg

    def get_model_path(self, name: str) -> Path:
        """返回角色模型目录的绝对路径。"""
        char_cfg = self.get_character(name)
        return resolve_path(char_cfg["model_path"])

    def get_metadata(self, name: str) -> dict:
        """读取角色的 metadata.json（如果存在）。"""
        meta_path = resolve_path(f"characters/{name}/metadata.json")
        if meta_path.exists():
            with open(meta_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def save_metadata(self, name: str, metadata: dict) -> Path:
        """保存角色 metadata.json。"""
        meta_path = resolve_path(f"characters/{name}/metadata.json")
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
        logger.info("角色元数据已保存：%s", meta_path)
        return meta_path

    def init_character(
        self,
        name: str,
        display_name: str,
        language: str = "ja",
    ) -> Path:
        """初始化角色目录结构（不移动/删除任何已有素材）。"""
        char_dir = resolve_path(f"characters/{name}")
        for subdir in ["raw_materials", "cleaned_segments", "models", "tests"]:
            (char_dir / subdir).mkdir(parents=True, exist_ok=True)

        metadata = {
            "id": name,
            "display_name": display_name,
            "source_language": language,
            "target_language": language,
            "model_path": f"characters/{name}/models",
            "model_format": "gpt_sovits_v2",
            "sample_rate": 24000,
        }
        return self.save_metadata(name, metadata)
