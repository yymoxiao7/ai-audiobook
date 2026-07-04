"""场景提取模块。

从文本中抽取场景信息（室内/室外、天气、地点等），用于后续音效与 BGM 匹配。
"""

import logging
import re
from pathlib import Path
from typing import Any

from ..utils.config_loader import load_yaml, resolve_path

logger = logging.getLogger(__name__)


class SceneExtractor:
    """场景提取器。"""

    DEFAULT_SCENE_KEYWORDS = {
        "雪": ["雪", "下雪", "积雪", "雪花"],
        "雨": ["雨", "下雨", "雨滴", "雨声"],
        "风": ["风", "寒风", "冷风", "刮风"],
        "室内": ["房间", "屋内", "室内", "家里", "书房"],
        "室外": ["街道", "路上", "户外", "外面", "校园"],
        "门": ["门", "开门", "关门", "推门"],
    }

    def __init__(self, keyword_map: dict | None = None):
        """
        Args:
            keyword_map: 场景标签到关键词列表的映射。
        """
        self.keyword_map = keyword_map or self.DEFAULT_SCENE_KEYWORDS

    def extract(self, text: str) -> list[str]:
        """基于关键词提取场景标签。"""
        tags: set[str] = set()
        for tag, keywords in self.keyword_map.items():
            for kw in keywords:
                if kw in text:
                    tags.add(tag)
                    break
        return sorted(tags)

    def extract_from_segments(self, segments: list[dict[str, Any]]) -> dict[int, list[str]]:
        """为每个段落提取场景标签，返回 {segment_id: [tag, ...]}。"""
        result: dict[int, list[str]] = {}
        for seg in segments:
            seg_id = seg.get("id")
            text = seg.get("text", "")
            result[seg_id] = self.extract(text)
        return result
