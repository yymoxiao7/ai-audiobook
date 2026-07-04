"""
混音模块。

功能：
- 按顺序拼接语音片段
- 叠加音效（SFX），支持按时间或文件名触发
- 循环播放 BGM，并在语音时段做 ducking
- 输出 24kHz 单声道 WAV
"""

import os
import re
from pathlib import Path
from typing import Any

from pydub import AudioSegment

from .utils import ensure_dir, get_wav_duration_ms


class MixerError(Exception):
    """混音相关异常。"""


def _find_asset(assets_dir: Path, keywords: list[str]) -> Path | None:
    """在资源目录中按关键词查找文件。"""
    if not assets_dir.exists():
        return None
    for f in sorted(assets_dir.iterdir()):
        if not f.is_file():
            continue
        low = f.name.lower()
        if any(k.lower() in low for k in keywords):
            return f
    return None


def _parse_trigger(trigger: str, file_positions: dict[str, int]) -> int:
    """解析 trigger 字符串为毫秒位置。"""
    trigger = trigger.strip()
    if trigger.startswith("start:"):
        return int(trigger.split(":", 1)[1])
    if trigger.startswith("after:"):
        fname = trigger.split(":", 1)[1]
        if fname in file_positions:
            return file_positions[fname]
        # 尝试匹配文件名
        for k, v in file_positions.items():
            if k == fname or Path(k).stem == fname:
                return v
    raise MixerError(f"无法解析 trigger：{trigger}")


def mix(
    manifest: list[dict[str, Any]],
    output_path: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    """
    混音主函数。

    Args:
        manifest: TTS 产出的片段清单，每项含 file/role/text/duration_ms
        output_path: 输出 wav 路径
        config: 全局配置

    Returns:
        混音信息字典，包含时长、使用的 SFX/BGM、缺失资源等
    """
    mix_cfg = config.get("mix", {})
    assets_dir = config.get("assets", {}).get("audio_assets")
    sample_rate = mix_cfg.get("sample_rate", 24000)
    channels = mix_cfg.get("channels", 1)

    # 1. 拼接语音
    dialogue = AudioSegment.empty()
    file_positions: dict[str, int] = {}
    cursor = 0
    for item in manifest:
        wav_path = Path(item["file"])
        if not wav_path.exists():
            # 缺失音频时填充等长静音，避免整段错位
            duration_ms = item.get("duration_ms", 0)
            seg = AudioSegment.silent(duration=duration_ms, frame_rate=sample_rate)
        else:
            seg = AudioSegment.from_wav(str(wav_path))
            seg = seg.set_frame_rate(sample_rate).set_channels(channels)
        file_positions[Path(item["file"]).name] = cursor
        dialogue += seg
        cursor += len(seg)

    final = dialogue
    info = {
        "duration_ms": len(final),
        "sfx": [],
        "bgm": None,
        "missing": [],
    }

    # 2. 叠加 SFX
    for sfx_cfg in mix_cfg.get("sfx", []):
        asset_path = _find_asset(assets_dir, sfx_cfg.get("keywords", []))
        if not asset_path:
            msg = f"未找到音效：{sfx_cfg.get('name')}（关键词：{sfx_cfg.get('keywords')}）"
            print(f"⚠️ {msg}")
            info["missing"].append(msg)
            continue

        try:
            sfx = AudioSegment.from_file(str(asset_path))
            volume_db = sfx_cfg.get("volume_db", 0)
            if volume_db:
                sfx = sfx + volume_db

            trigger = sfx_cfg.get("trigger", "start:0")
            start_ms = _parse_trigger(trigger, file_positions)

            if sfx_cfg.get("loop"):
                interval = sfx_cfg.get("interval_ms", 8000)
                pos = start_ms
                while pos < len(final):
                    final = final.overlay(sfx, position=pos)
                    info["sfx"].append({"name": sfx_cfg["name"], "position_ms": pos})
                    pos += interval
            else:
                final = final.overlay(sfx, position=start_ms)
                info["sfx"].append({"name": sfx_cfg["name"], "position_ms": start_ms})
        except Exception as exc:
            msg = f"音效 {sfx_cfg.get('name')} 叠加失败：{exc}"
            print(f"⚠️ {msg}")
            info["missing"].append(msg)

    # 3. 叠加 BGM 并做 ducking
    bgm_keywords = mix_cfg.get("bgm_keywords", ["bgm", "music", "配乐"])
    bgm_path = _find_asset(assets_dir, bgm_keywords)
    if bgm_path:
        try:
            bgm = AudioSegment.from_file(str(bgm_path))
            bgm = bgm.set_frame_rate(sample_rate).set_channels(channels)
            bgm_volume = mix_cfg.get("bgm_volume_db", -20)
            ducking_db = mix_cfg.get("bgm_ducking_db", -8)
            fade_in = mix_cfg.get("bgm_fade_in_ms", 3000)
            fade_out = mix_cfg.get("bgm_fade_out_ms", 5000)

            # 循环 BGM 到最终长度
            bgm_loop = AudioSegment.empty()
            while len(bgm_loop) < len(final):
                bgm_loop += bgm
            bgm_loop = bgm_loop[: len(final)]
            bgm_loop = bgm_loop + bgm_volume
            bgm_loop = bgm_loop.fade_in(fade_in).fade_out(fade_out)

            # 在语音时段压低 BGM（简单 ducking）
            if ducking_db:
                for item in manifest:
                    fname = Path(item["file"]).name
                    pos = file_positions.get(fname, 0)
                    end = pos + item.get("duration_ms", 0)
                    if end > pos:
                        bgm_loop = (
                            bgm_loop[:pos]
                            + (bgm_loop[pos:end] + ducking_db)
                            + bgm_loop[end:]
                        )

            final = final.overlay(bgm_loop)
            info["bgm"] = {"file": str(bgm_path), "volume_db": bgm_volume, "ducking_db": ducking_db}
        except Exception as exc:
            msg = f"BGM 叠加失败：{exc}"
            print(f"⚠️ {msg}")
            info["missing"].append(msg)
    else:
        msg = "未找到 BGM 文件"
        print(f"⚠️ {msg}")
        info["missing"].append(msg)

    # 4. 导出
    ensure_dir(output_path.parent)
    final.export(
        str(output_path),
        format="wav",
        parameters=["-ar", str(sample_rate), "-ac", str(channels)],
    )
    info["output_path"] = str(output_path)
    info["output_size"] = os.path.getsize(output_path)
    return info
