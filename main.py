#!/usr/bin/env python3
"""
AI 有声书一键生成入口。

用法：
    python main.py --input projects/tennis_prince/冬天与雪 \
                   --output projects/tennis_prince/output/winter.mp4

可选参数：
    --config            指定配置文件（默认 config.yaml）
    --dry-run           只生成剧本/翻译，不生成音频/视频
    --skip-translation  强制跳过翻译
    --force             覆盖已存在的中间产物
"""

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# 把仓库根目录加入 PYTHONPATH，以便导入 projects.tennis_prince.audiobook
REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))

# 加载 .env 环境变量（不覆盖已存在的环境变量）
load_dotenv(REPO_ROOT / ".env", override=False)

from projects.tennis_prince.audiobook.config import load_config
from projects.tennis_prince.audiobook.logger import create_run, write_run_log
from projects.tennis_prince.audiobook.mixer import MixerError, mix
from projects.tennis_prince.audiobook.script_parser import parse_novel
from projects.tennis_prince.audiobook.subtitle import build_timeline, save_timeline, to_srt
from projects.tennis_prince.audiobook.translator import Translator, TranslationError
from projects.tennis_prince.audiobook.tts_engine import TTSEngine, load_mapping, save_mapping
from projects.tennis_prince.audiobook.utils import ensure_dir
from projects.tennis_prince.audiobook.video import VideoError, render_video


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI 有声书一键生成")
    parser.add_argument("--input", type=Path, help="同人文文本路径")
    parser.add_argument("--output", type=Path, help="输出视频路径")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config.yaml", help="配置文件路径")
    parser.add_argument("--dry-run", action="store_true", help="仅生成剧本和翻译，不渲染音视频")
    parser.add_argument("--skip-translation", action="store_true", help="强制跳过翻译")
    parser.add_argument("--force", action="store_true", help="强制重新生成中间产物")
    return parser.parse_args()


def should_run(stage: str, cfg: dict[str, Any], force: bool, output_path: Path | None = None) -> bool:
    """判断某个阶段是否需要执行。"""
    if not cfg.get("pipeline", {}).get(stage, True):
        print(f"   [{stage}] 已在配置中关闭，跳过")
        return False
    if force:
        return True
    if output_path and output_path.exists() and output_path.stat().st_size > 0:
        print(f"   [{stage}] 输出已存在且非空：{output_path}，跳过（加 --force 可重跑）")
        return False
    return True


def main() -> int:
    args = parse_args()
    start_time = time.time()

    print("=" * 60)
    print("AI 有声书一键生成")
    print("=" * 60)

    # 1. 加载配置
    print("\n[1/7] 加载配置...")
    try:
        config = load_config(args.config, repo_root=REPO_ROOT)
    except Exception as exc:
        print(f"❌ 配置加载失败：{exc}", file=sys.stderr)
        return 1

    text_path = args.input or config["input"]["text"]
    video_path = args.output or config["output"]["video"]
    mixed_audio_path = config["output"]["mixed_audio"]
    mapping_path = config["output"]["mapping"]
    timeline_path = config["output"]["timeline"]
    runs_dir = config["output"]["runs"]

    if not text_path.exists():
        print(f"❌ 输入文本不存在：{text_path}", file=sys.stderr)
        return 1

    # 创建运行日志目录
    run_id, run_dir = create_run(runs_dir)
    print(f"   run_id: {run_id}")
    print(f"   输入：{text_path}")
    print(f"   输出：{video_path}")

    errors: list[str] = []

    # 2. 剧本解析
    print("\n[2/7] 剧本解析...")
    try:
        segments = parse_novel(text_path)
        print(f"   解析得到 {len(segments)} 个片段")
        for i, s in enumerate(segments[:5], 1):
            print(f"      {i}. [{s['role']}/{s['emotion']}] {s['text'][:40]}...")
        if len(segments) > 5:
            print(f"      ... 共 {len(segments)} 段")
    except Exception as exc:
        print(f"❌ 剧本解析失败：{exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print("\n🛑 --dry-run 模式，提前结束。")
        return 0

    # 3. 翻译
    print("\n[3/7] 翻译层...")
    translator = Translator(config)
    if args.skip_translation:
        config["translation"]["target_language"] = config["translation"].get("source_language", "zh")
    try:
        translation_result = translator.translate_segments(segments)
        backend = translation_result.get("backend", "unknown")
        print(f"   翻译后端：{backend}")
        if backend != "identity":
            print(f"   目标语言：{translation_result['target_language']}")
            if translation_result.get("missing_terms"):
                print(f"   未命中术语：{translation_result['missing_terms']}")
    except TranslationError as exc:
        print(f"⚠️ 翻译失败，使用原文回退：{exc}")
        translation_result = {
            "backend": "fallback",
            "segments": [
                {
                    "role": s["role"],
                    "source": s["text"],
                    "translated": s["text"],
                    "emotion": s.get("emotion", "calm"),
                    "scene": s.get("scene", "general"),
                }
                for s in segments
            ],
            "missing_terms": [],
        }
        errors.append(str(exc))

    # 4. TTS 推理
    print("\n[4/7] TTS 推理...")
    tts_engine = TTSEngine(config)
    mapping = load_mapping(mapping_path)
    if not mapping:
        print(f"   未找到映射文件：{mapping_path}，将按 segments 顺序生成/查找音频")
    else:
        print(f"   已加载映射文件：{mapping_path}（{len(mapping)} 段）")

    tts_output_dir = Path(config["output"]["runs"]) / run_id / "tts"
    try:
        tts_results, manifest = tts_engine.synthesize_segments(
            translation_result["segments"],
            mapping=mapping,
            output_dir=tts_output_dir,
        )
        success_count = sum(1 for r in tts_results if r.ok())
        print(f"   TTS 成功 {success_count}/{len(tts_results)}")
        for r in tts_results:
            if not r.ok():
                errors.append(r.error or "未知 TTS 错误")
                print(f"      ✗ {r.role}: {r.error}")
    except Exception as exc:
        print(f"❌ TTS 阶段失败：{exc}", file=sys.stderr)
        return 1

    # 5. 混音
    print("\n[5/7] 混音编排...")
    mix_info: dict[str, Any] = {"skipped": True}
    if should_run("mix", config, args.force, mixed_audio_path):
        try:
            mix_info = mix(manifest, mixed_audio_path, config)
            print(f"   混音完成：{mixed_audio_path}")
            print(f"   时长：{mix_info['duration_ms'] / 1000:.2f}s")
            if mix_info.get("missing"):
                print(f"   缺失资源：{mix_info['missing']}")
                errors.extend(mix_info["missing"])
        except MixerError as exc:
            print(f"❌ 混音失败：{exc}", file=sys.stderr)
            return 1
    else:
        mix_info = {"skipped": True, "output_path": str(mixed_audio_path)}

    # 6. 字幕时间轴
    print("\n[6/7] 字幕时间轴...")
    existing_audio_dir = Path(config["tts"]["existing_dir"])
    events = build_timeline(manifest, mapping or {}, existing_audio_dir)
    save_timeline(events, timeline_path)
    srt_path = timeline_path.with_suffix(".srt")
    to_srt(events, srt_path)
    print(f"   时间轴已保存：{timeline_path}")
    print(f"   SRT 字幕已保存：{srt_path}")

    # 7. 视频渲染
    print("\n[7/7] 视频渲染...")
    picture_path = config["project"]["picture"]
    if should_run("video", config, args.force, video_path):
        try:
            render_video(events, picture_path, mixed_audio_path, video_path, config)
        except VideoError as exc:
            print(f"❌ 视频渲染失败：{exc}", file=sys.stderr)
            return 1

    # 8. 写入运行日志
    tts_files = [r.wav_path for r in tts_results if r.ok() and r.wav_path]
    log_path = write_run_log(
        run_dir=run_dir,
        run_id=run_id,
        config=config,
        segments=segments,
        translation=translation_result,
        tts_files=tts_files,
        mix_info=mix_info,
        subtitle_info={"timeline_path": str(timeline_path), "srt_path": str(srt_path)},
        video_path=video_path,
        errors=errors,
    )
    print(f"\n📝 运行日志：{log_path}")

    elapsed = time.time() - start_time
    print("\n" + "=" * 60)
    print("🎉 全部完成！")
    print(f"   输出视频：{video_path}")
    print(f"   文件大小：{video_path.stat().st_size / 1024 / 1024:.2f} MB")
    print(f"   总耗时：{elapsed:.1f}s")
    print("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
