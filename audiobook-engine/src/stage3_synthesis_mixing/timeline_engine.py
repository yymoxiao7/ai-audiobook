"""动态时间轴计算模块。

基于已有 v2 混音经验：
- 按结构化脚本顺序拼接语音
- 根据每段实际时长自动计算起始时间
- 音效提前 0.3 秒触发
- BGM 从 0 开始循环铺设
"""

import logging
from pathlib import Path
from typing import Any

from ..utils.config_loader import resolve_path
from .audio_utils import get_duration_ms

logger = logging.getLogger(__name__)


class TimelineEngine:
    """动态时间轴引擎。"""

    def __init__(self, config: dict):
        """
        Args:
            config: pipeline.yaml 中的 mixing 配置。
        """
        self.config = config
        self.sfx_lead_ms = int(config.get("sfx_lead_ms", 300))
        self.scene_gap_ms = int(config.get("scene_gap", 1.0) * 1000)

    def build_timeline(
        self,
        script: dict[str, Any],
        voice_segments_dir: Path | str,
    ) -> dict[str, Any]:
        """根据脚本与实际语音时长构建时间轴。

        Args:
            script: LLM 解析后的结构化脚本，包含 segments / sfx / bgm。
            voice_segments_dir: 已生成的语音片段目录。

        Returns:
            包含 total_duration_ms、segments、sfx_events、bgm_events 的时间轴字典。
        """
        voice_segments_dir = Path(voice_segments_dir)
        segments = script.get("segments", [])

        timeline_segments: list[dict[str, Any]] = []
        cursor_ms = 0

        for seg in segments:
            seg_id = seg.get("id")
            filename = seg.get("audio_file") or f"{seg_id:03d}.wav"
            audio_path = voice_segments_dir / filename

            if not audio_path.exists():
                logger.warning("语音文件不存在，假设时长 0：%s", audio_path)
                duration_ms = 0
            else:
                duration_ms = get_duration_ms(audio_path)

            timeline_segments.append({
                "id": seg_id,
                "type": seg.get("type", "narration"),
                "character": seg.get("character", "narrator"),
                "text": seg.get("text", ""),
                "ja_text": seg.get("ja_text", ""),
                "audio_file": str(audio_path),
                "start_ms": cursor_ms,
                "end_ms": cursor_ms + duration_ms,
                "duration_ms": duration_ms,
                "emotion": seg.get("emotion", "calm"),
                "speed": seg.get("speed", 1.0),
            })

            cursor_ms += duration_ms + self.scene_gap_ms

        total_duration_ms = cursor_ms - self.scene_gap_ms if cursor_ms > 0 else 0

        # 处理音效事件：提前 sfx_lead_ms，但不小于 0
        sfx_events: list[dict[str, Any]] = []
        for seg in segments:
            seg_id = seg.get("id")
            seg_timeline = next((s for s in timeline_segments if s["id"] == seg_id), None)
            if seg_timeline is None:
                continue
            for sfx in seg.get("sfx", []):
                start_ms = max(0, seg_timeline["start_ms"] - self.sfx_lead_ms)
                sfx_events.append({
                    "label": sfx.get("label"),
                    "path": sfx.get("path"),
                    "start_ms": start_ms,
                    "trigger_segment_id": seg_id,
                })

        # BGM 事件：从 0 开始覆盖整个时长
        bgm_events: list[dict[str, Any]] = []
        bgm = script.get("bgm")
        if bgm:
            bgm_events.append({
                "emotion": bgm if isinstance(bgm, str) else bgm.get("emotion", "calm"),
                "start_ms": 0,
                "end_ms": total_duration_ms,
            })

        timeline = {
            "story_id": script.get("story_id", "unknown"),
            "total_duration_ms": total_duration_ms,
            "segments": timeline_segments,
            "sfx_events": sfx_events,
            "bgm_events": bgm_events,
        }
        logger.info("时间轴构建完成：%d 段语音，总时长 %.2fs", len(timeline_segments), total_duration_ms / 1000.0)
        return timeline
