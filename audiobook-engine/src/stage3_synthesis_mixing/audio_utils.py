"""Stage 3 音频工具函数。"""

import logging
import subprocess
from pathlib import Path

import numpy as np
from pydub import AudioSegment

logger = logging.getLogger(__name__)


def load_audio(path: Path | str, target_sr: int | None = None) -> AudioSegment:
    """加载音频文件。"""
    audio = AudioSegment.from_file(str(path))
    if target_sr is not None and audio.frame_rate != target_sr:
        audio = audio.set_frame_rate(target_sr)
    return audio


def ensure_format(
    audio: AudioSegment,
    sample_rate: int = 24000,
    channels: int = 1,
) -> AudioSegment:
    """确保音频为指定采样率与声道数。"""
    if audio.frame_rate != sample_rate:
        audio = audio.set_frame_rate(sample_rate)
    if audio.channels != channels:
        audio = audio.set_channels(channels)
    return audio


def export_audio(
    audio: AudioSegment,
    output_path: Path | str,
    sample_rate: int = 24000,
    channels: int = 1,
) -> Path:
    """导出 WAV 音频。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    audio = ensure_format(audio, sample_rate, channels)
    audio.export(
        output_path,
        format="wav",
        parameters=["-ar", str(sample_rate), "-ac", str(channels)],
    )
    return output_path


def get_duration_ms(path: Path | str) -> int:
    """获取音频时长（毫秒）。"""
    return len(AudioSegment.from_file(str(path)))


def adjust_speed_ffmpeg(
    input_path: Path | str,
    output_path: Path | str,
    speed: float = 1.0,
    sample_rate: int = 24000,
    channels: int = 1,
) -> Path:
    """使用 ffmpeg 调整音频语速。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i", str(input_path),
            "-filter:a", f"atempo={speed}",
            "-ar", str(sample_rate),
            "-ac", str(channels),
            str(output_path),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return output_path


def build_silence(ms: int, sample_rate: int = 24000, channels: int = 1) -> AudioSegment:
    """生成静音片段。"""
    return AudioSegment.silent(duration=ms, frame_rate=sample_rate).set_channels(channels)
