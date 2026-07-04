"""多轨道混音引擎。

基于已有 pydub + ffmpeg 经验：
- 语音轨道顺序拼接
- 音效轨道支持淡入淡出与音量调整
- BGM 轨道支持循环铺设、淡入淡出、语音 ducking
- 输出 24kHz 单声道 WAV
"""

import logging
from pathlib import Path
from typing import Any

from pydub import AudioSegment

from ..utils.config_loader import resolve_path
from .audio_utils import build_silence, ensure_format, export_audio, load_audio

logger = logging.getLogger(__name__)


class MixingEngine:
    """有声书多轨道混音器。"""

    def __init__(self, config: dict):
        """
        Args:
            config: pipeline.yaml 中的 mixing 配置。
        """
        self.config = config
        self.voice_volume = config.get("voice_volume", 0.0)
        self.sfx_volume = config.get("sfx_volume", -6.0)
        self.bgm_volume = config.get("bgm_volume", -12.0)
        self.ducking_amount = config.get("ducking_amount", 6.0)
        self.fade_in_ms = int(config.get("fade_in_ms", 3000))
        self.fade_out_ms = int(config.get("fade_out_ms", 5000))
        self.sample_rate = int(config.get("output_sample_rate", 24000))
        self.channels = int(config.get("output_channels", 1))

    def _load_or_silent(self, path: Path | str, duration_ms: int) -> AudioSegment:
        """加载音频或返回等长静音。"""
        try:
            return load_audio(path, target_sr=self.sample_rate)
        except Exception as exc:
            logger.warning("无法加载 %s：%s，使用静音替代", path, exc)
            return build_silence(duration_ms, self.sample_rate, self.channels)

    def _build_voice_track(self, timeline: dict[str, Any]) -> AudioSegment:
        """构建语音轨道。"""
        total_ms = timeline["total_duration_ms"]
        if total_ms <= 0:
            return build_silence(0, self.sample_rate, self.channels)

        track = build_silence(total_ms, self.sample_rate, self.channels)
        for seg in timeline["segments"]:
            audio = self._load_or_silent(seg["audio_file"], seg["duration_ms"])
            audio = ensure_format(audio, self.sample_rate, self.channels)
            audio = audio + self.voice_volume
            track = track.overlay(audio, position=seg["start_ms"])
        return track

    def _build_sfx_track(self, timeline: dict[str, Any]) -> AudioSegment:
        """构建音效轨道。"""
        total_ms = timeline["total_duration_ms"]
        if total_ms <= 0:
            return build_silence(0, self.sample_rate, self.channels)

        track = build_silence(total_ms, self.sample_rate, self.channels)
        for event in timeline.get("sfx_events", []):
            path = event.get("path")
            if not path:
                continue
            full_path = resolve_path(f"assets/sfx/{path}")
            try:
                audio = load_audio(full_path, target_sr=self.sample_rate)
            except Exception as exc:
                logger.warning("无法加载音效 %s：%s", full_path, exc)
                continue

            audio = ensure_format(audio, self.sample_rate, self.channels)
            audio = audio + self.sfx_volume
            # 淡入淡出，避免突兀
            fade_ms = min(300, len(audio) // 4)
            audio = audio.fade_in(fade_ms).fade_out(fade_ms)

            start_ms = max(0, event.get("start_ms", 0))
            track = track.overlay(audio, position=start_ms)
        return track

    def _build_bgm_track(self, timeline: dict[str, Any]) -> AudioSegment:
        """构建 BGM 轨道（循环 + 淡入淡出 + ducking）。"""
        total_ms = timeline["total_duration_ms"]
        if total_ms <= 0:
            return build_silence(0, self.sample_rate, self.channels)

        bgm_events = timeline.get("bgm_events", [])
        if not bgm_events:
            return build_silence(total_ms, self.sample_rate, self.channels)

        emotion = bgm_events[0].get("emotion", "calm")
        bgm_cfg_path = resolve_path("config/bgm_mapping.yaml")
        import yaml
        with open(bgm_cfg_path, "r", encoding="utf-8") as f:
            bgm_cfg = yaml.safe_load(f) or {}

        candidates = bgm_cfg.get("file_map", {}).get(emotion, [])
        if not candidates or candidates[0].endswith(".gitkeep"):
            logger.warning("未找到情绪 '%s' 的 BGM 文件，使用静音", emotion)
            return build_silence(total_ms, self.sample_rate, self.channels)

        bgm_path = resolve_path(f"assets/bgm/{candidates[0]}")
        try:
            bgm = load_audio(bgm_path, target_sr=self.sample_rate)
        except Exception as exc:
            logger.warning("无法加载 BGM %s：%s", bgm_path, exc)
            return build_silence(total_ms, self.sample_rate, self.channels)

        bgm = ensure_format(bgm, self.sample_rate, self.channels)
        bgm = bgm + self.bgm_volume

        # 循环铺设
        looped = AudioSegment.empty()
        while len(looped) < total_ms:
            looped += bgm
        looped = looped[:total_ms]
        looped = looped.fade_in(self.fade_in_ms).fade_out(self.fade_out_ms)

        # 语音 ducking：在语音段降低 BGM
        return self._apply_ducking(looped, timeline)

    def _apply_ducking(self, bgm: AudioSegment, timeline: dict[str, Any]) -> AudioSegment:
        """在语音活跃时段降低 BGM 音量。"""
        segments = timeline.get("segments", [])
        if not segments or self.ducking_amount <= 0:
            return bgm

        # 将 bgm 切分为语音段与非语音段，对语音段应用增益降低
        result = AudioSegment.empty()
        last_end = 0
        for seg in segments:
            start = seg["start_ms"]
            end = seg["end_ms"]
            if start < 0:
                start = 0
            if end > len(bgm):
                end = len(bgm)

            if last_end < start:
                result += bgm[last_end:start]
            if start < end:
                voiced = bgm[start:end] - self.ducking_amount
                result += voiced
            last_end = end

        if last_end < len(bgm):
            result += bgm[last_end:]

        return result

    def mix(
        self,
        timeline: dict[str, Any],
        output_path: Path | str,
    ) -> Path:
        """根据时间轴混音并导出最终文件。

        Args:
            timeline: 由 TimelineEngine 生成的时间轴字典。
            output_path: 输出 WAV 路径。

        Returns:
            输出文件路径。
        """
        logger.info("开始混音，输出：%s", output_path)
        voice_track = self._build_voice_track(timeline)
        sfx_track = self._build_sfx_track(timeline)
        bgm_track = self._build_bgm_track(timeline)

        # 合并轨道
        final = voice_track.overlay(sfx_track).overlay(bgm_track)
        final = ensure_format(final, self.sample_rate, self.channels)

        return export_audio(final, output_path, self.sample_rate, self.channels)
