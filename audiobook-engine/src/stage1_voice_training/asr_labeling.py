"""ASR 标注模块。

基于已有经验：使用 FunASR（paraformer / SenseVoice）对清洗后的切片进行
本地或远程 ASR，生成 GPT-SoVITS 训练所需的 `{wav_path}|{speaker}|{language}|{text}` 格式列表。
"""

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


class ASRLabeler:
    """ASR 标注器。"""

    def __init__(
        self,
        backend: str = "paraformer",
        language: str = "ja",
        model_size: str = "large",
    ):
        """
        Args:
            backend: ASR 后端，可选 paraformer / sensevoice / whisper。
            language: 音频语言。
            model_size: 模型大小（paraformer/sensevoice 使用）。
        """
        self.backend = backend
        self.language = language
        self.model_size = model_size

    def _find_run_asr_script(self) -> Path | None:
        """查找本地 GPT-SoVITS 的 run_asr.py 脚本。"""
        candidates = [
            Path("tools/run_asr.py"),
            Path("../tools/run_asr.py"),
            Path("../../tools/run_asr.py"),
        ]
        for cand in candidates:
            if cand.exists():
                return cand.resolve()
        return None

    def transcribe_directory(
        self,
        input_dir: Path | str,
        output_dir: Path | str,
        output_name: str = "slices",
    ) -> Path:
        """对输入目录中的 wav 文件执行 ASR 并输出标注文件。

        Returns:
            标注文件路径（{output_dir}/{output_name}.list）。
        """
        input_dir = Path(input_dir)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        run_asr = self._find_run_asr_script()
        if run_asr is None:
            raise FileNotFoundError(
                "未找到 run_asr.py，请确保 GPT-SoVITS 工具脚本在项目中可用"
            )

        logger.info("使用 ASR 脚本：%s", run_asr)
        cmd = [
            sys.executable,
            str(run_asr),
            "-i", str(input_dir),
            "-o", str(output_dir),
            "-l", self.language,
            "-b", self.backend,
        ]
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if result.returncode != 0:
            logger.error(result.stdout)
            raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)

        src = output_dir / "slices.list"
        dst = output_dir / f"{output_name}.list"
        if src.exists():
            os.replace(src, dst)
        if not dst.exists():
            raise FileNotFoundError(f"ASR 未生成标注文件：{dst}")

        logger.info("ASR 标注完成：%s", dst)
        return dst

    def load_labels(self, list_path: Path | str) -> list[dict]:
        """读取 GPT-SoVITS 格式的 list 文件。"""
        entries: list[dict] = []
        with open(list_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split("|")
                if len(parts) >= 4:
                    entries.append({
                        "wav_path": parts[0],
                        "speaker": parts[1],
                        "language": parts[2],
                        "text": parts[3],
                    })
        return entries

    def save_labels(self, entries: list[dict], output_path: Path | str) -> Path:
        """将标注条目保存为 GPT-SoVITS 格式。"""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            for entry in entries:
                f.write(
                    f"{entry['wav_path']}|{entry['speaker']}|"
                    f"{entry['language']}|{entry['text']}\n"
                )
        return output_path
