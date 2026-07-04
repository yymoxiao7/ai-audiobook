"""通用工具函数。"""

import re
import wave
from pathlib import Path


def get_wav_duration_ms(wav_path: Path) -> int:
    """使用标准库 wave 读取 wav 时长（毫秒）。"""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        if rate == 0:
            return 0
        return int(frames / rate * 1000)


def normalize_filename(text: str, max_len: int = 40) -> str:
    """将文本转换为安全的文件名片段。"""
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]", "_", text)
    return cleaned[:max_len].strip("_")


def ensure_dir(path: Path) -> Path:
    """确保目录存在，返回路径。"""
    path.mkdir(parents=True, exist_ok=True)
    return path
