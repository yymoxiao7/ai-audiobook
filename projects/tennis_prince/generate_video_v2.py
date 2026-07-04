#!/usr/bin/env python3
"""
双角色同人文有声书视频生成脚本（修复版 v2）。

修复点：
1. 每个时间段只显示一条字幕，不再叠加“上一句”。
2. 字幕位置移到画面最底部（距离底部 5% 高度），水平居中、多行整体居中。
3. 字幕时间轴基于 source 语音片段的实际时长；若提供了 Whisper 映射文件，
   则按映射关系把正确的原文片段对应到每个音频片段。
4. 背景图片全程静止，等比缩放填充 1920x1080，不足黑边。
5. 保留双角色颜色：越前蓝、幸村紫、旁白白。

用法：
    python generate_video_v2.py                 # 生成完整视频
    python generate_video_v2.py --test 30       # 先生成 30 秒测试视频
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import textwrap
import wave
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

# ===================== 用户配置 =====================
PROJECT_ROOT = Path(__file__).resolve().parent
IMAGE_PATH = PROJECT_ROOT / "pictuer" / "幸越.jpg"
TEXT_PATH = PROJECT_ROOT / "冬天与雪"
AUDIO_DIR = PROJECT_ROOT / "audio" / "winter"
AUDIO_WAV = PROJECT_ROOT / "output" / "winter_audiobook_v2.wav"
OUTPUT_MP4 = PROJECT_ROOT / "output" / "winter_video_v2.mp4"
TIMELINE_JSON = PROJECT_ROOT / "output" / "video_timeline_v2.json"
MAPPING_JSON = PROJECT_ROOT / "output" / "audio_text_mapping.json"

FFMPEG_EXE = "ffmpeg"

# 视频规格
WIDTH, HEIGHT = 1920, 1080
FPS = 24
FONT_SIZE = 46
BOTTOM_MARGIN = int(HEIGHT * 0.05)  # 字幕底部距离画面底部 5%
OUTLINE = 2
MAX_TEXT_WIDTH_RATIO = 0.85

# 角色颜色（RGB）
COLORS = {
    "ryoma": (0x4A, 0x90, 0xD9),    # 越前龙马：蓝色
    "yukimura": (0x8B, 0x5C, 0xF6), # 幸村精市：紫色
    "narrator": (0xFF, 0xFF, 0xFF), # 旁白：白色
}

ROLE_LABELS = {
    "ryoma": "越前",
    "yukimura": "幸村",
    "narrator": "旁白",
}

FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]

# 音频片段播放顺序（与 mix_audiobook.py 中的 ordered_files 一致，排除 yukimura_004）
AUDIO_ORDER = [
    "narrator_001.wav", "narrator_002.wav", "narrator_003.wav",
    "yukimura_001.wav", "ryoma_001.wav",
    "narrator_004.wav", "narrator_005.wav", "narrator_006.wav", "narrator_007.wav",
    "yukimura_002.wav", "ryoma_002.wav",
    "narrator_008.wav", "narrator_009.wav", "yukimura_003.wav",
    "narrator_010.wav", "ryoma_003.wav",
    "narrator_011.wav", "narrator_012.wav", "narrator_013.wav",
]


def error_exit(msg: str) -> None:
    print(f"❌ 错误：{msg}", file=sys.stderr)
    sys.exit(1)


def check_dependencies() -> None:
    """检查必要的外部依赖。"""
    if subprocess.run(["which", FFMPEG_EXE], stdout=subprocess.DEVNULL).returncode != 0:
        error_exit("未找到 ffmpeg，请先安装 FFmpeg")
    for path in (IMAGE_PATH, TEXT_PATH, AUDIO_WAV):
        if not path.exists():
            error_exit(f"输入文件不存在：{path}")


def detect_speaker_from_prefix(prefix: str) -> str | None:
    """根据前缀中的角色名推断说话人。"""
    if "幸村" in prefix or "精市" in prefix:
        return "yukimura"
    if "龙马" in prefix or "越前" in prefix:
        return "ryoma"
    return None


def parse_text(text_path: Path) -> list[dict[str, Any]]:
    """
    读取同人文文本，按自然阅读顺序拆分成带角色标记的片段。
    一段话中可能包含：叙述前缀 + 对话引号 + 叙述后缀。
    """
    raw = text_path.read_text(encoding="utf-8")
    lines = [l.strip() for l in raw.splitlines() if l.strip()]
    if lines and lines[0].startswith("【"):
        lines = lines[1:]

    segments: list[dict[str, Any]] = []
    for para in lines:
        quotes = list(re.finditer(r"＂([^＂]*)＂", para))
        if not quotes:
            segments.append({"role": "narrator", "text": para})
            continue

        cursor = 0
        last_speaker: str | None = None
        for m in quotes:
            prefix = para[cursor:m.start()]
            quote_text = m.group(1)

            # 引号前的叙述文本作为旁白
            if prefix.strip():
                clean = prefix.strip().rstrip("，。")
                if clean:
                    segments.append({"role": "narrator", "text": clean})
                    # 叙述前缀里出现角色名时，可作为下一句对话说话人的线索
                    inferred = detect_speaker_from_prefix(prefix)
                    if inferred:
                        last_speaker = inferred

            # 推断说话人
            speaker = detect_speaker_from_prefix(prefix)
            if speaker is None:
                speaker = last_speaker
            if speaker is None:
                # 向前查找最近出现的非旁白角色
                for prev in reversed(segments):
                    if prev["role"] != "narrator":
                        speaker = prev["role"]
                        break
            if speaker is None:
                speaker = "narrator"

            segments.append({"role": speaker, "text": quote_text})
            last_speaker = speaker
            cursor = m.end()

        tail = para[cursor:]
        if tail.strip():
            segments.append({"role": "narrator", "text": tail.strip().rstrip("，。")})

    return segments


def get_wav_duration_ms(wav_path: Path) -> int:
    """使用标准库 wave 读取 wav 时长（毫秒）。"""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        if rate == 0:
            return 0
        return int(frames / rate * 1000)


def load_mapping(mapping_path: Path) -> dict[str, dict[str, Any]] | None:
    """加载音频文件名 -> 字幕文本/角色的映射。"""
    if not mapping_path.exists():
        return None
    data = json.loads(mapping_path.read_text(encoding="utf-8"))
    # 支持 {filename: {text, role}} 或 {filename: {text, role, source_index}}
    return {k: v for k, v in data.items()}


def build_events_from_mapping(
    mapping: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """根据映射和音频顺序/时长构建时间轴事件。"""
    events = []
    cursor_ms = 0
    for fname in AUDIO_ORDER:
        if fname not in mapping:
            error_exit(f"映射文件缺少 {fname}，请重新生成映射")
        item = mapping[fname]
        duration_ms = get_wav_duration_ms(AUDIO_DIR / fname)
        events.append({
            "file": fname,
            "role": item["role"],
            "text": item["text"],
            "start_ms": cursor_ms,
            "end_ms": cursor_ms + duration_ms,
        })
        cursor_ms += duration_ms
    return events


def build_events_sequential(text_segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """未提供映射时的兜底方案：按 AUDIO_ORDER 顺序一一对应文本片段。"""
    if len(text_segments) != len(AUDIO_ORDER):
        error_exit(
            f"文本片段数（{len(text_segments)}）与音频片段数（{len(AUDIO_ORDER)}）不一致，"
            "请提供映射文件或检查输入"
        )
    events = []
    cursor_ms = 0
    for fname, t_seg in zip(AUDIO_ORDER, text_segments):
        duration_ms = get_wav_duration_ms(AUDIO_DIR / fname)
        events.append({
            "file": fname,
            "role": t_seg["role"],
            "text": t_seg["text"],
            "start_ms": cursor_ms,
            "end_ms": cursor_ms + duration_ms,
        })
        cursor_ms += duration_ms
    return events


def load_font(size: int) -> ImageFont.FreeTypeFont:
    """加载可用的中文字体。"""
    for path in FONT_CANDIDATES:
        p = Path(path)
        if not p.exists():
            continue
        try:
            return ImageFont.truetype(str(p), size, index=0)
        except Exception:
            continue
    error_exit("未找到可用的中文字体，请安装 PingFang 或 Heiti 字体")


def load_background(image_path: Path) -> Image.Image:
    """加载背景图并等比缩放填充为 1920x1080 黑色底图。"""
    img = Image.open(image_path).convert("RGB")
    src_w, src_h = img.size
    scale = min(WIDTH / src_w, HEIGHT / src_h)
    new_w, new_h = int(src_w * scale), int(src_h * scale)
    img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    background = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    offset = ((WIDTH - new_w) // 2, (HEIGHT - new_h) // 2)
    background.paste(img, offset)
    return background


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> str:
    """按最大宽度自动换行，尽量保持语义完整。"""
    bbox = draw.textbbox((0, 0), text, font=font)
    if bbox[2] - bbox[0] <= max_width:
        return text
    chars_per_line = max(1, len(text) // 2)
    while chars_per_line > 1:
        wrapped = textwrap.fill(text, width=chars_per_line)
        ok = True
        for line in wrapped.splitlines():
            bbox = draw.textbbox((0, 0), line, font=font)
            if bbox[2] - bbox[0] > max_width:
                ok = False
                break
        if ok:
            return wrapped
        chars_per_line -= 1
    return textwrap.fill(text, width=1)


def render_text_layer(text: str, role: str, font: ImageFont.FreeTypeFont) -> Image.Image:
    """渲染单行/多行字幕为 RGBA 图层，整体底部水平居中、多行内部居中。"""
    color = COLORS.get(role, COLORS["narrator"])
    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    max_width = int(WIDTH * MAX_TEXT_WIDTH_RATIO)
    wrapped = wrap_text(draw, text, font, max_width)
    lines = wrapped.splitlines()

    # 计算整体高度
    ascent, descent = font.getmetrics()
    line_height = ascent + descent
    line_spacing = 12
    total_height = len(lines) * line_height + max(0, len(lines) - 1) * line_spacing
    base_y = HEIGHT - BOTTOM_MARGIN - total_height

    for i, line in enumerate(lines):
        # 每行水平居中，垂直按行中心对齐
        y = base_y + i * (line_height + line_spacing) + line_height // 2
        draw.text(
            (WIDTH // 2, y),
            line,
            font=font,
            fill=(*color, 255),
            anchor="mm",
            stroke_width=OUTLINE,
            stroke_fill=(0, 0, 0, 255),
        )
    return layer


def fade_alpha(progress_ms: float, duration_ms: float, fade_in_ms: float = 300, fade_out_ms: float = 300) -> float:
    """计算当前进度下的不透明度（0~1）。"""
    fade_in = min(fade_in_ms, duration_ms / 2)
    fade_out = min(fade_out_ms, duration_ms / 2)
    if progress_ms < fade_in and fade_in > 0:
        return progress_ms / fade_in
    if progress_ms > duration_ms - fade_out and fade_out > 0:
        return (duration_ms - progress_ms) / fade_out
    return 1.0


def render_frames(
    events: list[dict[str, Any]],
    background: Image.Image,
    output_path: Path,
    audio_path: Path,
    test_duration_ms: int | None = None,
) -> None:
    """逐帧渲染并通过 rawvideo 管道交给 FFmpeg 编码。"""
    total_ms = events[-1]["end_ms"] if events else 0
    if test_duration_ms is not None:
        total_ms = min(total_ms, test_duration_ms)
    total_frames = math.ceil(total_ms / 1000.0 * FPS)

    font = load_font(FONT_SIZE)

    # 预渲染所有事件的字幕图层
    layers: list[Image.Image] = []
    for ev in events:
        label = ROLE_LABELS.get(ev["role"], "旁白")
        text = f"{label}：{ev['text']}"
        layers.append(render_text_layer(text, ev["role"], font))

    cmd = [
        FFMPEG_EXE,
        "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", str(audio_path),
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "24000",
        "-ac", "1",
        "-shortest",
        str(output_path),
    ]

    print("🎬 正在合成视频...")
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        for frame_idx in range(total_frames):
            t_ms = int(frame_idx * 1000 / FPS)
            # 定位当前事件
            ev_idx = 0
            for i, ev in enumerate(events):
                if ev["start_ms"] <= t_ms < ev["end_ms"]:
                    ev_idx = i
                    break
                if t_ms >= ev["end_ms"] and i == len(events) - 1:
                    ev_idx = i

            frame = background.copy().convert("RGBA")
            ev = events[ev_idx]
            progress = t_ms - ev["start_ms"]
            duration = ev["end_ms"] - ev["start_ms"]

            alpha = fade_alpha(progress, duration)
            layer = layers[ev_idx].copy()
            if alpha < 1.0:
                layer.putalpha(int(alpha * 255))
            frame.paste(layer, (0, 0), layer)

            proc.stdin.write(frame.convert("RGB").tobytes())

            if (frame_idx + 1) % FPS == 0:
                sec = (frame_idx + 1) // FPS
                total_sec = total_ms // 1000
                print(f"   已渲染 {sec}s / {total_sec}s", end="\r")
    except BrokenPipeError:
        pass
    finally:
        stdout, _ = proc.communicate()
    print()

    if proc.returncode != 0:
        if stdout:
            print(stdout.decode("utf-8", errors="ignore"))
        error_exit("FFmpeg 视频合成失败")

    print(f"✅ 视频导出完成：{output_path}")


def save_timeline(events: list[dict[str, Any]], output_path: Path) -> None:
    """保存时间轴 JSON 供检查。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(events, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="修复版双角色同人文有声书视频生成")
    parser.add_argument("--test", type=int, default=None, metavar="SECONDS",
                        help="生成测试视频，长度秒数（例如 --test 30）")
    parser.add_argument("--mapping", type=Path, default=MAPPING_JSON,
                        help="音频->文本映射 JSON 文件")
    parser.add_argument("--output", type=Path, default=OUTPUT_MP4,
                        help="输出视频路径")
    args = parser.parse_args()

    print("=" * 50)
    print("双角色同人文有声书视频生成（修复版 v2）")
    print("=" * 50)

    check_dependencies()

    print("\n1️⃣ 解析文本...")
    text_segments = parse_text(TEXT_PATH)
    print(f"   共解析 {len(text_segments)} 个文本片段")

    print("\n2️⃣ 读取音频片段...")
    audio_count = len(AUDIO_ORDER)
    total_ms = sum(get_wav_duration_ms(AUDIO_DIR / f) for f in AUDIO_ORDER)
    print(f"   共 {audio_count} 段音频，总时长 {total_ms / 1000:.2f}s")

    print("\n3️⃣ 构建字幕时间轴...")
    mapping = load_mapping(args.mapping)
    if mapping is not None:
        print(f"   使用映射文件：{args.mapping}")
        events = build_events_from_mapping(mapping)
    else:
        print("   未找到映射文件，使用顺序兜底方案")
        events = build_events_sequential(text_segments)
    save_timeline(events, TIMELINE_JSON)
    print(f"   时间轴已保存：{TIMELINE_JSON}")

    # 打印时间轴供人工核对
    print("\n   字幕时间轴预览：")
    for ev in events:
        start = ev["start_ms"] / 1000
        end = ev["end_ms"] / 1000
        role_label = ROLE_LABELS.get(ev["role"], "旁白")
        text = ev["text"][:40] + "..." if len(ev["text"]) > 40 else ev["text"]
        print(f"   [{start:7.2f}s - {end:7.2f}s] {role_label}：{text}")

    print("\n4️⃣ 合成视频...")
    background = load_background(IMAGE_PATH)
    test_ms = args.test * 1000 if args.test else None
    render_frames(events, background, args.output, AUDIO_WAV, test_ms)

    print("\n🎉 全部完成！")
    print(f"输出文件：{args.output}")


if __name__ == "__main__":
    main()
