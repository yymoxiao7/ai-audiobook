"""
字幕时间轴模块。

基于 source 语音片段的实际时长构建时间轴，
优先使用 mapping 中的角色/文本，比 Whisper 更稳定。
同时保留 Whisper 入口作为辅助校验。
"""

import json
from pathlib import Path
from typing import Any

from .utils import ensure_dir, get_wav_duration_ms


def build_timeline(
    manifest: list[dict[str, Any]],
    mapping: dict[str, dict[str, Any]],
    audio_dir: Path,
) -> list[dict[str, Any]]:
    """
    根据 manifest 顺序和 mapping 构建字幕时间轴。

    Args:
        manifest: 混音使用的片段清单（含 file/role/text/duration_ms）
        mapping: 文件名 -> {role, text} 映射
        audio_dir: source 音频目录，用于重新核对时长

    Returns:
        事件列表，每项含 role/text/start_ms/end_ms/file
    """
    events = []
    cursor_ms = 0
    for item in manifest:
        fname = Path(item["file"]).name
        role = item.get("role", mapping.get(fname, {}).get("role", "narrator"))
        text = item.get("text", mapping.get(fname, {}).get("text", ""))

        wav_path = audio_dir / fname
        duration_ms = item.get("duration_ms")
        if not duration_ms and wav_path.exists():
            duration_ms = get_wav_duration_ms(wav_path)
        if not duration_ms:
            duration_ms = 0

        events.append({
            "file": fname,
            "role": role,
            "text": text,
            "start_ms": cursor_ms,
            "end_ms": cursor_ms + duration_ms,
        })
        cursor_ms += duration_ms

    return events


def save_timeline(timeline: list[dict[str, Any]], output_path: Path) -> Path:
    """保存时间轴 JSON。"""
    ensure_dir(output_path.parent)
    output_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def to_srt(timeline: list[dict[str, Any]], output_path: Path) -> Path:
    """将时间轴导出为 SRT 字幕文件。"""

    def _ms_to_srt(ms: int) -> str:
        hours = ms // 3600000
        minutes = (ms % 3600000) // 60000
        seconds = (ms % 60000) // 1000
        millis = ms % 1000
        return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

    lines = []
    for i, ev in enumerate(timeline, start=1):
        lines.append(str(i))
        lines.append(f"{_ms_to_srt(ev['start_ms'])} --> {_ms_to_srt(ev['end_ms'])}")
        role_label = {"ryoma": "越前", "yukimura": "幸村"}.get(ev["role"], "旁白")
        lines.append(f"{role_label}：{ev['text']}")
        lines.append("")

    ensure_dir(output_path.parent)
    output_path.write_text("\n".join(lines).strip(), encoding="utf-8")
    return output_path
