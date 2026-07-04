"""
同人文文本解析模块。

将自由文本拆分为带角色/情绪/场景标记的片段，供后续翻译、TTS、字幕使用。
"""

import re
from pathlib import Path
from typing import Any


# 情绪关键词映射（简单规则，后续可扩展为模型判断）
EMOTION_KEYWORDS = {
    "excited": ["兴奋", "开心", "高兴", "笑", "惊喜", "激动", "欢呼"],
    "lazy": ["懒", "困", "疲倦", "无精打采", "慵懒"],
    "serious": ["严肃", "认真", "冷", "沉", "怒", "生气", "警告"],
    "gentle": ["温柔", "轻轻", "柔", "暖", "安慰"],
}

# 默认角色推断关键词
ROLE_KEYWORDS = {
    "yukimura": ["幸村", "精市"],
    "ryoma": ["龙马", "越前"],
}


def detect_speaker(prefix: str) -> str | None:
    """根据前缀中的角色名推断说话人。"""
    for role, keywords in ROLE_KEYWORDS.items():
        if any(k in prefix for k in keywords):
            return role
    return None


def detect_emotion(text: str) -> str:
    """根据关键词判断情绪，返回最匹配的情绪标签。"""
    text = text.lower()
    scores = {}
    for emotion, keywords in EMOTION_KEYWORDS.items():
        scores[emotion] = sum(1 for k in keywords if k in text)
    if not scores or max(scores.values()) == 0:
        return "calm"
    return max(scores, key=scores.get)


def detect_scene(text: str) -> str:
    """简单场景分类。"""
    if any(k in text for k in ["雪", "冷", "冬天", "寒潮", "积雪"]):
        return "snow"
    if any(k in text for k in ["房间", "书房", "门", "家"]):
        return "indoor"
    if any(k in text for k in ["街", "路", "走", "超市"]):
        return "street"
    return "general"


def parse_novel(text_path: Path) -> list[dict[str, Any]]:
    """
    读取同人文文本并解析为片段列表。

    返回片段字段：
      - role: narrator / ryoma / yukimura
      - text: 原文
      - emotion: 情绪标签
      - scene: 场景标签
      - type: narration / dialogue
    """
    raw = text_path.read_text(encoding="utf-8")
    lines = [l.strip() for l in raw.splitlines() if l.strip()]

    # 移除标题行，如 【冬天与雪】
    if lines and lines[0].startswith("【"):
        lines = lines[1:]

    segments: list[dict[str, Any]] = []
    last_speaker: str | None = None

    for para in lines:
        scene = detect_scene(para)
        quotes = list(re.finditer(r"＂([^＂]*)＂", para))
        if not quotes:
            segments.append({
                "role": "narrator",
                "text": para,
                "emotion": detect_emotion(para),
                "scene": scene,
                "type": "narration",
            })
            continue

        cursor = 0
        for m in quotes:
            prefix = para[cursor:m.start()]
            quote_text = m.group(1)

            # 引号前的叙述文本作为旁白
            if prefix.strip():
                clean = prefix.strip().rstrip("，。")
                if clean:
                    segments.append({
                        "role": "narrator",
                        "text": clean,
                        "emotion": detect_emotion(clean),
                        "scene": scene,
                        "type": "narration",
                    })
                    # 叙述前缀里出现角色名时，可作为下一句对话说话人的线索
                    inferred = detect_speaker(prefix)
                    if inferred:
                        last_speaker = inferred

            # 推断说话人
            speaker = detect_speaker(prefix)
            if speaker is None:
                speaker = last_speaker
            if speaker is None:
                # 向前查找最近出现的非旁白角色
                for prev in reversed(segments):
                    if prev["role"] != "narrator":
                        speaker = prev["role"]
                        break
            if speaker is None:
                speaker = "narrator"

            segments.append({
                "role": speaker,
                "text": quote_text,
                "emotion": detect_emotion(quote_text),
                "scene": scene,
                "type": "dialogue",
            })
            last_speaker = speaker
            cursor = m.end()

        tail = para[cursor:]
        if tail.strip():
            tail_clean = tail.strip().rstrip("，。")
            segments.append({
                "role": "narrator",
                "text": tail_clean,
                "emotion": detect_emotion(tail_clean),
                "scene": scene,
                "type": "narration",
            })

    # 兜底：纯对话段落按 yukimura / ryoma 交替校正
    dialogue_order = ["yukimura", "ryoma"]
    dialogue_idx = 0
    corrected: list[dict[str, Any]] = []
    for seg in segments:
        if seg["role"] == "narrator":
            corrected.append(seg)
        else:
            seg["role"] = dialogue_order[dialogue_idx % len(dialogue_order)]
            dialogue_idx += 1
            corrected.append(seg)

    return corrected
