"""音效/BGM 匹配模块。

根据场景标签、动作标签和情绪标签，从配置中查找对应的音效与 BGM 文件。
"""

import logging
from pathlib import Path
from typing import Any

from ..utils.config_loader import load_yaml, resolve_path

logger = logging.getLogger(__name__)


class SFXMatcher:
    """音效与 BGM 匹配器。"""

    def __init__(self, sfx_mapping_path: Path | str = "config/sfx_mapping.yaml"):
        """
        Args:
            sfx_mapping_path: 音效映射配置文件路径。
        """
        self.sfx_cfg = load_yaml(sfx_mapping_path)
        self.file_map: dict[str, str] = self.sfx_cfg.get("file_map", {})

    def match_sfx(
        self,
        scene_tags: list[str],
        action_tags: list[str],
    ) -> list[dict[str, Any]]:
        """根据场景/动作标签匹配音效文件。

        Returns:
            音效事件列表，每个事件包含 label 和相对 assets/sfx 的 path。
        """
        events: list[dict[str, Any]] = []
        seen: set[str] = set()

        scenes = self.sfx_cfg.get("scenes", {})
        actions = self.sfx_cfg.get("actions", {})

        for tag in scene_tags:
            candidates = scenes.get(tag, [])
            for cand in candidates:
                if cand in seen:
                    continue
                seen.add(cand)
                path = self.file_map.get(cand)
                if path:
                    events.append({"label": cand, "path": path})

        for tag in action_tags:
            candidates = actions.get(tag, [])
            for cand in candidates:
                if cand in seen:
                    continue
                seen.add(cand)
                path = self.file_map.get(cand)
                if path:
                    events.append({"label": cand, "path": path})

        return events
