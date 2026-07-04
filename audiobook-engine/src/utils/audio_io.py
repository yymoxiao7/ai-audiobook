"""音频 I/O 工具封装。"""

import subprocess
from pathlib import Path

from pydub import AudioSegment


def load_audio(path: Path | str, target_sample_rate: int | None = None) -> AudioSegment:
    """加载音频文件，可选重采样。

    Args:
        path: 音频文件路径。
        target_sample_rate: 如果指定，统一重采样到该采样率。

    Returns:
        pydub AudioSegment 对象。
    """
    audio = AudioSegment.from_file(str(path))
    if target_sample_rate is not None and audio.frame_rate != target_sample_rate:
        audio = audio.set_frame_rate(target_sample_rate)
    return audio


def export_audio(
    audio: AudioSegment,
    output_path: Path | str,
    sample_rate: int = 24000,
    channels: int = 1,
) -> Path:
    """导出音频为 WAV 格式。

    Args:
        audio: 输入音频段。
        output_path: 输出路径。
        sample_rate: 输出采样率。
        channels: 输出声道数。

    Returns:
        输出文件路径。
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if audio.frame_rate != sample_rate:
        audio = audio.set_frame_rate(sample_rate)
    if audio.channels != channels:
        audio = audio.set_channels(channels)

    audio.export(
        output_path,
        format="wav",
        parameters=["-ar", str(sample_rate), "-ac", str(channels)],
    )
    return output_path


def get_duration_ms(path: Path | str) -> int:
    """返回音频文件时长（毫秒）。"""
    return len(AudioSegment.from_file(str(path)))


def resample_file(
    input_path: Path | str,
    output_path: Path | str,
    sample_rate: int = 24000,
    channels: int = 1,
) -> Path:
    """使用 ffmpeg 重采样/转码单个音频文件。"""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-ar",
            str(sample_rate),
            "-ac",
            str(channels),
            "-sample_fmt",
            "s16",
            str(output_path),
        ],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return output_path
