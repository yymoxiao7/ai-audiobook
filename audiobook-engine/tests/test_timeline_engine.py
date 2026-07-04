"""动态时间轴模块测试。"""

from pathlib import Path

import pytest

from src.stage3_synthesis_mixing.timeline_engine import TimelineEngine


def test_build_timeline_with_empty_segments(tmp_path):
    """空脚本应返回总时长为 0 的时间轴。"""
    engine = TimelineEngine({"sfx_lead_ms": 300, "scene_gap": 1.0})
    timeline = engine.build_timeline({"segments": []}, tmp_path)
    assert timeline["total_duration_ms"] == 0
    assert timeline["segments"] == []


def test_build_timeline_missing_audio(tmp_path):
    """缺失音频文件时，段时长应视为 0 且不会崩溃。"""
    engine = TimelineEngine({"sfx_lead_ms": 300, "scene_gap": 1.0})
    script = {
        "story_id": "test",
        "segments": [
            {
                "id": 1,
                "type": "narration",
                "character": "narrator",
                "text": "测试",
                "audio_file": "nonexistent.wav",
                "sfx": [{"label": "door", "path": "action/door_open.wav"}],
            }
        ],
    }
    timeline = engine.build_timeline(script, tmp_path)
    assert timeline["segments"][0]["duration_ms"] == 0
    assert timeline["sfx_events"][0]["start_ms"] == 0
