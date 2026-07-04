"""Demucs 人声分离封装。

基于已有经验：使用 htdemucs_ft 模型 + two-stems=vocals，输出 vocals.wav 与
no_vocals.wav，并通过 no_vocals 能量占比检测 BGM 残留。
"""

import logging
import math
import shutil
import subprocess
import sys
from pathlib import Path

from pydub import AudioSegment

from ..utils.audio_io import load_audio

logger = logging.getLogger(__name__)


class DemucsSeparator:
    """封装 Demucs 人声/伴奏分离。"""

    def __init__(
        self,
        model: str = "htdemucs_ft",
        two_stems: str = "vocals",
        device: str | None = None,
        bgm_ratio_threshold: float = 0.10,
        bgm_dbfs_threshold: float = -40.0,
    ):
        """
        Args:
            model: Demucs 模型名称，如 htdemucs_ft。
            two_stems: 分离的两条音轨名称，默认 vocals（人声/伴奏）。
            device: 运算设备，None 表示使用 Demucs 默认。
            bgm_ratio_threshold: 判定存在 BGM 的伴奏能量占比阈值。
            bgm_dbfs_threshold: 判定存在 BGM 的伴奏 dBFS 阈值。
        """
        self.model = model
        self.two_stems = two_stems
        self.device = device
        self.bgm_ratio_threshold = bgm_ratio_threshold
        self.bgm_dbfs_threshold = bgm_dbfs_threshold

    @staticmethod
    def _rms_to_dbfs(rms: float) -> float:
        """将 RMS 转换为 dBFS（16-bit 参考）。"""
        if rms <= 0:
            return -999.0
        return 20 * math.log10(rms / 32768.0)

    def separate_file(self, input_path: Path | str, output_dir: Path | str) -> tuple[Path, Path]:
        """分离单个音频文件。

        Args:
            input_path: 输入音频路径。
            output_dir: 输出目录。

        Returns:
            (vocals_path, no_vocals_path)
        """
        input_path = Path(input_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        vocals_path = output_dir / "htdemucs" / input_path.stem / "vocals.wav"
        no_vocals_path = vocals_path.with_name("no_vocals.wav")

        if vocals_path.exists() and no_vocals_path.exists():
            logger.info("Demucs 输出已存在，跳过：%s", vocals_path)
            return vocals_path, no_vocals_path

        cmd = [
            sys.executable,
            "-m",
            "demucs",
            "--two-stems",
            self.two_stems,
            "-n",
            self.model,
            "-o",
            str(output_dir),
            str(input_path),
        ]
        if self.device:
            cmd.extend(["-d", self.device])

        logger.info("运行 Demucs：%s", " ".join(cmd))
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if result.returncode != 0:
            logger.error(result.stdout)
            raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)

        if not vocals_path.exists():
            raise FileNotFoundError(f"Demucs 未生成人声文件：{vocals_path}")

        return vocals_path, no_vocals_path

    def separate_directory(
        self,
        input_dir: Path | str,
        output_dir: Path | str,
    ) -> list[tuple[Path, Path, dict]]:
        """批量分离目录下所有 wav 文件。

        Returns:
            每个文件的 (vocals_path, no_vocals_path, metadata) 列表。
        """
        input_dir = Path(input_dir)
        output_dir = Path(output_dir)
        wav_files = sorted(input_dir.glob("*.wav"))
        results: list[tuple[Path, Path, dict]] = []

        for wav_path in wav_files:
            vocals_path, no_vocals_path = self.separate_file(wav_path, output_dir)
            orig_audio = load_audio(wav_path)
            nv_audio = load_audio(no_vocals_path)

            orig_rms = orig_audio.rms if orig_audio.rms > 0 else 1e-10
            nv_rms = nv_audio.rms if nv_audio.rms > 0 else 0.0
            ratio = nv_rms / orig_rms if orig_rms > 0 else 0.0
            nv_dbfs = self._rms_to_dbfs(nv_rms)
            has_bgm = ratio >= self.bgm_ratio_threshold and nv_dbfs >= self.bgm_dbfs_threshold

            meta = {
                "source": wav_path.name,
                "duration_sec": round(len(orig_audio) / 1000.0, 2),
                "has_bgm": bool(has_bgm),
                "no_vocals_dbfs": round(nv_dbfs, 2),
                "no_vocals_ratio": round(ratio, 4),
            }
            results.append((vocals_path, no_vocals_path, meta))
            logger.info("%s -> has_bgm=%s", wav_path.name, has_bgm)

            # 将 vocals.wav 复制到输出根目录，便于后续训练直接使用
            clean_path = output_dir / f"{wav_path.stem}.wav"
            shutil.copy2(vocals_path, clean_path)

        return results
