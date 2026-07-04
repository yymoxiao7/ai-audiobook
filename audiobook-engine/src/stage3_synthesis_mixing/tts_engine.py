"""TTS 推理封装。

基于已有经验：
- 旁白通常使用较慢语速（0.85x）
- 对话使用正常语速（1.0x）
- 输出统一为 24kHz 单声道 WAV
- 支持本地 GPT-SoVITS API 与远程 SSH 调用两种方式
"""

import json
import logging
import tarfile
import tempfile
from pathlib import Path

from pydub import AudioSegment

from ..utils.config_loader import resolve_path
from ..utils.remote_runner import RemoteRunner
from .audio_utils import adjust_speed_ffmpeg, ensure_format, export_audio, load_audio

logger = logging.getLogger(__name__)


class TTSEngine:
    """语音合成引擎封装。"""

    def __init__(self, config: dict):
        """
        Args:
            config: 已合并的 pipeline 配置。
        """
        self.config = config
        self.tts_cfg = config.get("tts", {})
        self.mixing_cfg = config.get("mixing", {})
        self.backend = self.tts_cfg.get("backend", "gpt_sovits_v2")
        self.api_url = self.tts_cfg.get("api_url", "http://localhost:9880")
        self.sample_rate = config.get("pipeline", {}).get("sample_rate", 24000)

    def _get_character_cfg(self, character_id: str) -> dict:
        characters = self.config.get("characters", {})
        if character_id not in characters:
            raise KeyError(f"未配置角色：{character_id}")
        return characters[character_id]

    def synthesize_local(
        self,
        text: str,
        character_id: str,
        output_path: Path | str,
        speed: float = 1.0,
    ) -> Path:
        """调用本地 GPT-SoVITS API 生成语音。"""
        import requests

        char_cfg = self._get_character_cfg(character_id)
        model_path = resolve_path(char_cfg["model_path"])
        ref_text = char_cfg.get("ref_text", "")

        payload = {
            "text": text,
            "text_language": self.tts_cfg.get("target_language", "ja"),
            "ref_text": ref_text,
            "ref_language": self.tts_cfg.get("ref_language", "ja"),
            "streaming_mode": False,
            "speed": speed,
        }

        logger.info("本地 TTS 请求：%s -> %s", character_id, output_path)
        resp = requests.post(f"{self.api_url}/", json=payload, timeout=300)
        resp.raise_for_status()

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(resp.content)

        if speed != 1.0:
            tmp = output_path.with_suffix(".tmp.wav")
            output_path.rename(tmp)
            adjust_speed_ffmpeg(tmp, output_path, speed, self.sample_rate, 1)
            tmp.unlink(missing_ok=True)

        return self._normalize(output_path)

    def synthesize_remote(
        self,
        text: str,
        character_id: str,
        output_path: Path | str,
        ref_audio: Path | str,
        speed: float = 1.0,
    ) -> Path:
        """通过 SSH/SCP 在远程 GPT-SoVITS 环境生成语音并下载。"""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        char_cfg = self._get_character_cfg(character_id)

        runner = RemoteRunner(self.config)
        remote_ws = f"/tmp/{character_id}_infer"
        runner.ensure_remote_dir(remote_ws)

        remote_ref = f"{remote_ws}/ref.wav"
        runner.upload(ref_audio, remote_ref)

        # 上传推理脚本（从项目根目录查找）
        infer_script_local = resolve_path("legacy/pipeline/remote_infer_gptsovits.py")
        if not infer_script_local.exists():
            raise FileNotFoundError(f"远程推理脚本不存在：{infer_script_local}")
        remote_script = f"{remote_ws}/remote_infer_gptsovits.py"
        runner.upload(infer_script_local, remote_script)

        segment_cfg = {
            "ref_audio": remote_ref,
            "ref_text": char_cfg.get("ref_text", ""),
            "ref_language": self.tts_cfg.get("ref_language", "ja"),
            "target_language": self.tts_cfg.get("target_language", "ja"),
            "sovits_weights": char_cfg.get("sovits_weights", ""),
            "gpt_weights": char_cfg.get("gpt_weights", ""),
            "version": "v2",
            "speed": speed,
            "top_k": 15,
            "top_p": 1.0,
            "temperature": 1.0,
            "text_split_method": "cut0",
            "segments": [{"id": 1, "text": text, "output_name": "out"}],
        }

        cfg_local = Path(tempfile.gettempdir()) / f"{character_id}_infer_cfg.json"
        with open(cfg_local, "w", encoding="utf-8") as f:
            json.dump(segment_cfg, f, ensure_ascii=False, indent=2)
        remote_cfg = f"{remote_ws}/segments.json"
        runner.upload(cfg_local, remote_cfg)

        remote_base = self.config.get("remote", {}).get("base_dir", "/root/GPT-SoVITS")
        remote_cmd = (
            f"cd {remote_base} && {runner.python} {remote_script} "
            f"--config {remote_cfg} --output {remote_ws}/out/"
        )
        logger.info("远程 TTS 执行：%s", remote_cmd)
        print(runner.run_remote(remote_cmd))

        # 打包下载
        runner.run_remote(f"cd {remote_ws}/out && tar -czf ../out.tar.gz *.wav")
        tar_local = Path(tempfile.gettempdir()) / f"{character_id}_out.tar.gz"
        runner.download(f"{remote_ws}/out.tar.gz", tar_local)

        out_dir = Path(tempfile.gettempdir()) / f"{character_id}_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(tar_local, "r:gz") as tar:
            tar.extractall(out_dir)

        wav_files = sorted(out_dir.glob("*.wav"))
        if not wav_files:
            raise FileNotFoundError("远程 TTS 未生成音频文件")

        wav_files[0].rename(output_path)
        return self._normalize(output_path)

    def _normalize(self, path: Path) -> Path:
        """统一输出格式为 24kHz 单声道。"""
        audio = load_audio(path)
        audio = ensure_format(audio, self.sample_rate, 1)
        export_audio(audio, path, self.sample_rate, 1)
        return path

    def synthesize(
        self,
        text: str,
        character_id: str,
        output_path: Path | str,
        ref_audio: Path | str | None = None,
        speed: float | None = None,
    ) -> Path:
        """根据配置选择本地或远程合成。"""
        if speed is None:
            speed = self.tts_cfg.get("default_speed", 1.0)

        if self.backend == "gpt_sovits_v2" and self.api_url:
            try:
                return self.synthesize_local(text, character_id, output_path, speed)
            except Exception as exc:  # pragma: no cover
                logger.warning("本地 TTS 失败，尝试远程：%s", exc)

        if ref_audio is None:
            raise ValueError("远程 TTS 需要提供参考音频路径 ref_audio")
        return self.synthesize_remote(text, character_id, output_path, ref_audio, speed)
