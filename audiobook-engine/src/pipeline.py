"""有声书生成主流水线 orchestrator。

整合三个阶段：
1. 角色声音训练（可选，模型已存在时跳过）
2. 文本解析（LLM 结构化）
3. 语音合成与混音
"""

import logging
from pathlib import Path

from .stage1_voice_training.character_manager import CharacterManager
from .stage2_text_parsing.llm_parser import LLMParser
from .stage2_text_parsing.scene_extractor import SceneExtractor
from .stage2_text_parsing.emotion_tagger import EmotionTagger
from .stage2_text_parsing.sfx_matcher import SFXMatcher
from .stage3_synthesis_mixing.mixing_engine import MixingEngine
from .stage3_synthesis_mixing.timeline_engine import TimelineEngine
from .stage3_synthesis_mixing.tts_engine import TTSEngine
from .utils.config_loader import load_pipeline_config, load_story_config, resolve_path
from .utils.logger import setup_logging

logger = logging.getLogger(__name__)


class AudiobookPipeline:
    """有声书生成流水线。"""

    def __init__(self, config_path: Path | str = "config/pipeline.yaml"):
        """
        Args:
            config_path: pipeline.yaml 路径。
        """
        self.config = load_pipeline_config(config_path)
        self.character_manager = CharacterManager(self.config.get("characters", {}))
        self.llm_parser = LLMParser(self.config.get("llm", {}))
        self.scene_extractor = SceneExtractor()
        self.emotion_tagger = EmotionTagger()
        self.sfx_matcher = SFXMatcher()

    def parse_story(self, story_id: str, raw_text: str) -> dict:
        """解析故事文本并补充场景/情绪/音效信息。"""
        story_cfg = load_story_config(story_id)
        characters = self.character_manager.list_characters()
        hints = {cfg.get("name", name): name for name, cfg in self.config.get("characters", {}).items()}

        parsed = self.llm_parser.parse_story(raw_text, character_hints=hints)
        parsed["story_id"] = story_id

        for seg in parsed.get("segments", []):
            text = seg.get("text", "")
            scene_tags = self.scene_extractor.extract(text)
            action_tags = seg.get("action_tags", [])
            emotion = self.emotion_tagger.normalize(seg.get("emotion", "calm"))
            seg["emotion"] = emotion
            seg["scene_tags"] = scene_tags
            seg["action_tags"] = action_tags
            seg["sfx"] = self.sfx_matcher.match_sfx(scene_tags, action_tags)

        parsed["bgm"] = self.emotion_tagger.tag_text(raw_text[:200])
        return parsed

    def synthesize_segments(
        self,
        script: dict,
        voice_segments_dir: Path | str,
    ) -> list[Path]:
        """为脚本中的每段生成语音。

        Args:
            script: 结构化脚本。
            voice_segments_dir: 语音片段输出目录。

        Returns:
            生成的音频文件路径列表。
        """
        voice_segments_dir = Path(voice_segments_dir)
        voice_segments_dir.mkdir(parents=True, exist_ok=True)

        tts = TTSEngine(self.config)
        output_files: list[Path] = []

        for seg in script.get("segments", []):
            seg_id = seg.get("id")
            character_id = seg.get("character", "narrator")
            if character_id == "narrator":
                # 默认使用故事配置中的 narrator 角色
                character_id = self.config.get("characters", {}).get("narrator", "yukimura")

            text = seg.get("ja_text") or seg.get("text", "")
            if not text:
                logger.warning("段落 %s 没有文本，跳过", seg_id)
                continue

            speed = seg.get("speed", self.config.get("tts", {}).get("default_speed", 1.0))
            output_file = voice_segments_dir / f"{seg_id:03d}.wav"
            ref_audio = self._resolve_ref_audio(character_id)

            try:
                tts.synthesize(text, character_id, output_file, ref_audio=ref_audio, speed=speed)
                output_files.append(output_file)
                seg["audio_file"] = output_file.name
            except Exception as exc:
                logger.error("段落 %s 合成失败：%s", seg_id, exc)
                raise

        return output_files

    def _resolve_ref_audio(self, character_id: str) -> Path | None:
        """解析角色参考音频路径。"""
        char_cfg = self.config.get("characters", {}).get(character_id, {})
        ref = char_cfg.get("ref_audio")
        if ref:
            return resolve_path(ref)
        # 默认尝试查找角色目录下的 reference.wav
        default = resolve_path(f"characters/{character_id}/raw_materials/reference.wav")
        if default.exists():
            return default
        return None

    def mix(
        self,
        script: dict,
        voice_segments_dir: Path | str,
        output_path: Path | str,
    ) -> Path:
        """生成时间轴并混音。"""
        timeline_engine = TimelineEngine(self.config.get("mixing", {}))
        timeline = timeline_engine.build_timeline(script, voice_segments_dir)

        mixing_engine = MixingEngine(self.config.get("mixing", {}))
        return mixing_engine.mix(timeline, output_path)

    def run(
        self,
        story_id: str,
        raw_text: str,
        voice_segments_dir: Path | str | None = None,
        output_path: Path | str | None = None,
    ) -> Path:
        """一键运行完整流程。

        Args:
            story_id: 故事 ID。
            raw_text: 同人文原文。
            voice_segments_dir: 语音片段输出目录，默认 stories/{story_id}/voice_segments。
            output_path: 最终混音输出路径，默认 stories/{story_id}/output/{story_id}.wav。

        Returns:
            最终混音文件路径。
        """
        setup_logging()
        logger.info("=== 开始有声书生成：%s ===", story_id)

        if voice_segments_dir is None:
            voice_segments_dir = resolve_path(f"stories/{story_id}/voice_segments")
        if output_path is None:
            output_path = resolve_path(f"stories/{story_id}/output/{story_id}.wav")

        logger.info("Step 1/3: 文本解析")
        script = self.parse_story(story_id, raw_text)

        logger.info("Step 2/3: 语音合成")
        self.synthesize_segments(script, voice_segments_dir)

        logger.info("Step 3/3: 混音")
        final_path = self.mix(script, voice_segments_dir, output_path)

        logger.info("=== 有声书生成完成：%s ===", final_path)
        return final_path
