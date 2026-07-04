"""语音活动检测（VAD）模块。

优先使用 Silero VAD（通过 torchaudio/torch.hub），本地缺少依赖时回退到
pydub.detect_nonsilent，保证训练和切片流程不中断。
"""

import logging
from pathlib import Path
from typing import Any

from pydub import AudioSegment
from pydub.silence import detect_nonsilent

from ..utils.audio_io import load_audio

logger = logging.getLogger(__name__)


class VADDetector:
    """语音活动检测器。"""

    def __init__(
        self,
        threshold: float = 0.5,
        min_speech_duration_ms: int = 250,
        min_silence_duration_ms: int = 300,
        sample_rate: int = 16000,
    ):
        """
        Args:
            threshold: Silero VAD 置信度阈值（0.0~1.0）。
            min_speech_duration_ms: 最短语音段长度（毫秒）。
            min_silence_duration_ms: 最短静音长度（毫秒），用于合并相邻语音。
            sample_rate: Silero VAD 要求的采样率。
        """
        self.threshold = threshold
        self.min_speech_duration_ms = min_speech_duration_ms
        self.min_silence_duration_ms = min_silence_duration_ms
        self.sample_rate = sample_rate
        self._model: Any | None = None
        self._utils: Any | None = None

    def _load_silero(self) -> tuple[Any, Any]:
        """加载 Silero VAD 模型，失败则返回 (None, None)。"""
        if self._model is not None:
            return self._model, self._utils
        try:
            import torch
        except ImportError:
            logger.warning("torch 未安装，无法使用 Silero VAD，将回退到 pydub")
            return None, None

        try:
            model, utils = torch.hub.load(
                repo_or_dir="snakers4/silero-vad",
                model="silero_vad",
                force_reload=False,
                onnx=False,
            )
            self._model = model
            self._utils = utils
            logger.info("Silero VAD 模型加载成功")
            return model, utils
        except Exception as exc:  # pragma: no cover
            logger.warning("加载 Silero VAD 失败：%s，将回退到 pydub", exc)
            return None, None

    def detect(self, audio_path: Path | str) -> list[tuple[int, int]]:
        """检测语音段，返回 [(start_ms, end_ms), ...]。"""
        audio_path = Path(audio_path)
        model, utils = self._load_silero()

        if model is None or utils is None:
            return self._detect_with_pydub(audio_path)

        try:
            return self._detect_with_silero(audio_path, model, utils)
        except Exception as exc:  # pragma: no cover
            logger.warning("Silero VAD 推理失败：%s，回退到 pydub", exc)
            return self._detect_with_pydub(audio_path)

    def _detect_with_silero(
        self,
        audio_path: Path,
        model: Any,
        utils: Any,
    ) -> list[tuple[int, int]]:
        import torch

        get_speech_timestamps = utils[0]
        read_audio = utils[2]

        wav = read_audio(str(audio_path), sampling_rate=self.sample_rate)
        timestamps = get_speech_timestamps(
            wav,
            model,
            sampling_rate=self.sample_rate,
            threshold=self.threshold,
            min_speech_duration_ms=self.min_speech_duration_ms,
            min_silence_duration_ms=self.min_silence_duration_ms,
        )
        return [
            (int(ts["start"] / self.sample_rate * 1000), int(ts["end"] / self.sample_rate * 1000))
            for ts in timestamps
        ]

    def _detect_with_pydub(self, audio_path: Path) -> list[tuple[int, int]]:
        """使用 pydub 检测非静音区间。"""
        audio = load_audio(audio_path, target_sample_rate=self.sample_rate)
        return detect_nonsilent(
            audio,
            min_silence_len=self.min_silence_duration_ms,
            silence_thresh=-40,
        )

    def slice_audio(
        self,
        audio_path: Path | str,
        output_dir: Path | str,
        min_duration_ms: int = 3000,
        max_duration_ms: int = 15000,
    ) -> list[Path]:
        """根据 VAD 结果切分音频并保存。"""
        audio_path = Path(audio_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        audio = load_audio(audio_path)
        regions = self.detect(audio_path)
        output_files: list[Path] = []
        idx = 0

        for start_ms, end_ms in regions:
            segment = audio[start_ms:end_ms]
            if len(segment) < min_duration_ms:
                continue
            if len(segment) > max_duration_ms:
                # 强制切分
                for split_start in range(0, len(segment), max_duration_ms):
                    split = segment[split_start : split_start + max_duration_ms]
                    if len(split) >= min_duration_ms:
                        idx += 1
                        out = output_dir / f"{idx:03d}.wav"
                        split.export(out, format="wav")
                        output_files.append(out)
            else:
                idx += 1
                out = output_dir / f"{idx:03d}.wav"
                segment.export(out, format="wav")
                output_files.append(out)

        logger.info("VAD 切分完成：%d 段 -> %s", len(output_files), output_dir)
        return output_files
