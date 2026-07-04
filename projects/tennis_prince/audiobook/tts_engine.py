"""
TTS 推理模块。

支持策略：
1. existing：直接使用已生成的音频片段（当前项目默认）。
2. gpt_sovits：调用本地 GPT-SoVITS 推理（需要外部环境，此处保留调用接口）。
3. cosyvoice / siliconflow：占位，可按需扩展。

如果某个片段没有对应的已生成音频，会尝试回退到 backend 生成；
生成失败则记录错误并继续，不中断整条流水线。
"""

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from .utils import ensure_dir, get_wav_duration_ms


class TTSError(Exception):
    """TTS 相关异常。"""


class TTSResult:
    """单个片段的 TTS 结果。"""

    def __init__(self, wav_path: Path | None, role: str, text: str, error: str | None = None):
        self.wav_path = wav_path
        self.role = role
        self.text = text
        self.error = error

    def ok(self) -> bool:
        return self.wav_path is not None and self.wav_path.exists()


class TTSEngine:
    """TTS 引擎封装。"""

    def __init__(self, config: dict[str, Any]):
        self.cfg = config.get("tts", {})
        self.backend = self.cfg.get("backend", "existing")
        self.existing_dir = Path(self.cfg.get("existing_dir", "projects/tennis_prince/audio/winter"))

    def synthesize_segments(
        self,
        segments: list[dict[str, Any]],
        mapping: dict[str, dict[str, Any]] | None = None,
        output_dir: Path | None = None,
    ) -> tuple[list[TTSResult], list[dict[str, Any]]]:
        """
        为每个片段生成/获取音频。

        Args:
            segments: 剧本片段列表
            mapping: 文件名 -> {role, text} 的映射（existing 模式下用于对齐）
            output_dir: 生成音频输出目录

        Returns:
            (tts_results, audio_manifest)
            audio_manifest 字段：file, role, text, duration_ms, tts_backend
        """
        if output_dir is None:
            output_dir = ensure_dir(self.existing_dir)
        else:
            output_dir = ensure_dir(output_dir)

        results: list[TTSResult] = []
        manifest: list[dict[str, Any]] = []

        # existing 模式：按 mapping 顺序复用音频
        if self.backend == "existing" and mapping:
            for fname, item in mapping.items():
                src = self.existing_dir / fname
                dst = output_dir / fname
                if src.exists():
                    shutil.copy2(src, dst)
                    duration_ms = get_wav_duration_ms(dst)
                    results.append(TTSResult(dst, item["role"], item["text"]))
                    manifest.append({
                        "file": str(dst),
                        "role": item["role"],
                        "text": item["text"],
                        "duration_ms": duration_ms,
                        "tts_backend": "existing",
                    })
                else:
                    err = f"缺少已生成音频：{src}"
                    results.append(TTSResult(None, item["role"], item["text"], err))
                    manifest.append({
                        "file": str(dst),
                        "role": item["role"],
                        "text": item["text"],
                        "duration_ms": 0,
                        "tts_backend": "missing",
                    })
            return results, manifest

        # 非 existing 模式：按 segments 顺序逐个生成
        for idx, seg in enumerate(segments):
            role = seg["role"]
            text = seg.get("translated") or seg["text"]
            fname = f"{role}_{idx+1:03d}.wav"
            dst = output_dir / fname
            res = self._synthesize_with_retry(role, text, dst)
            results.append(res)
            manifest.append({
                "file": str(dst),
                "role": role,
                "text": text,
                "duration_ms": get_wav_duration_ms(dst) if res.ok() else 0,
                "tts_backend": self.backend if res.ok() else "failed",
            })

        return results, manifest

    def _synthesize_with_retry(self, role: str, text: str, output_path: Path, max_retries: int = 3) -> TTSResult:
        """指数退避重试生成音频。"""
        wait = 2.0
        for attempt in range(max_retries):
            try:
                self._synthesize(role, text, output_path)
                return TTSResult(output_path, role, text)
            except Exception as exc:
                error = f"{role} TTS 失败（第 {attempt + 1}/{max_retries} 次）：{exc}"
                print(f"⚠️ {error}")
                if attempt < max_retries - 1:
                    time.sleep(wait)
                    wait *= 2
                else:
                    return TTSResult(None, role, text, error)
        return TTSResult(None, role, text, "未知错误")

    def _synthesize(self, role: str, text: str, output_path: Path) -> None:
        """根据后端调用具体推理逻辑。"""
        if self.backend == "existing":
            raise TTSError("existing 模式下未提供 mapping，无法生成新音频")
        if self.backend == "gpt_sovits":
            self._call_gpt_sovits(role, text, output_path)
        elif self.backend == "cosyvoice":
            self._call_cosyvoice(role, text, output_path)
        else:
            raise TTSError(f"不支持的 TTS 后端：{self.backend}")

    def _call_gpt_sovits(self, role: str, text: str, output_path: Path) -> None:
        """
        调用 GPT-SoVITS 推理。
        当前实现为外部命令调用示例，需要本地已安装 GPT-SoVITS 并配置好环境。
        """
        chars = self.cfg.get("gpt_sovits", {}).get("characters", {})
        if role not in chars:
            raise TTSError(f"未找到角色 {role} 的 GPT-SoVITS 配置")
        cfg = chars[role]
        model_dir = cfg.get("model_dir")
        ref_audio = cfg.get("ref_audio")
        ref_text = cfg.get("ref_text", "")
        if not model_dir or not ref_audio:
            raise TTSError(f"角色 {role} 的模型路径或参考音频未配置")

        # 这里仅作为示例命令，实际需根据本地 GPT-SoVITS 安装路径调整
        cmd = [
            "python", "-m", "gpt_sovits",
            "--model_dir", str(model_dir),
            "--ref_audio", str(ref_audio),
            "--ref_text", ref_text,
            "--text", text,
            "--output", str(output_path),
            "--top_k", str(self.cfg.get("gpt_sovits", {}).get("top_k", 20)),
            "--top_p", str(self.cfg.get("gpt_sovits", {}).get("top_p", 0.6)),
            "--temperature", str(self.cfg.get("gpt_sovits", {}).get("temperature", 0.6)),
            "--speed", str(self.cfg.get("gpt_sovits", {}).get("speed", 1.0)),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except FileNotFoundError as exc:
            raise TTSError("未找到 GPT-SoVITS 执行入口，请确认已安装并加入 PATH") from exc

    def _call_cosyvoice(self, role: str, text: str, output_path: Path) -> None:
        """CosyVoice 占位实现。"""
        raise TTSError("CosyVoice 后端尚未实现，欢迎接入本地 CosyVoice 服务或 API")


def load_mapping(mapping_path: Path) -> dict[str, dict[str, Any]]:
    """加载音频-字幕映射文件。"""
    if not mapping_path.exists():
        return {}
    return json.loads(mapping_path.read_text(encoding="utf-8"))


def save_mapping(mapping_path: Path, mapping: dict[str, dict[str, Any]]) -> None:
    """保存音频-字幕映射文件。"""
    ensure_dir(mapping_path.parent)
    mapping_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
