"""情绪标注模块。

基于关键词或 LLM 结果，为每个段落分配情绪标签，用于 BGM 选择。
"""

import logging
from typing import Any

logger = logging.getLogger(__name__)


class EmotionTagger:
    """情绪标注器。"""

    VALID_EMOTIONS = {
        "melancholic",
        "tense",
        "gentle",
        "romantic",
        "exciting",
        "calm",
    }

    KEYWORD_MAP = {
        "melancholic": ["悲伤", "难过", "寂寞", "孤独", "沉痛"],
        "tense": ["紧张", "危险", "激烈", "冲突", "焦虑"],
        "gentle": ["温柔", "轻柔", "安慰", "温暖", "平静"],
        "romantic": ["爱", "喜欢", "约会", "拥抱", "吻", "牵手"],
        "exciting": ["兴奋", "激动", "胜利", "欢呼", "惊喜"],
        "calm": ["安静", "宁静", "放松", "日常", "普通"],
    }

    def normalize(self, emotion: str) -> str:
        """将情绪字符串归一化为标准标签。"""
        normalized = emotion.lower().strip()
        if normalized in self.VALID_EMOTIONS:
            return normalized
        # 简单的同义词映射可在此扩展
        return "calm"

    def tag_text(self, text: str) -> str:
        """基于关键词为文本标注情绪。"""
        for emotion, keywords in self.KEYWORD_MAP.items():
            for kw in keywords:
                if kw in text:
                    return emotion
        return "calm"

    def tag_segments(self, segments: list[dict[str, Any]]) -> dict[int, str]:
        """为每个段落标注情绪，优先使用已有 emotion 字段。"""
        result: dict[int, str] = {}
        for seg in segments:
            seg_id = seg.get("id")
            emotion = seg.get("emotion")
            if emotion:
                result[seg_id] = self.normalize(emotion)
            else:
                result[seg_id] = self.tag_text(seg.get("text", ""))
        return result
