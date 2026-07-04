#!/usr/bin/env python3
"""
双角色同人文有声书视频生成脚本。

输入：
  - 静态图片（背景）
  - 同人文文本（已按角色标注）
  - 有声书音频（ winter_audiobook_v2.wav ）
输出：
  - MP4 视频（1920x1080，24fps，H.264，带字幕与原始音频）

实现说明：
- 使用 source 语音片段的实际时长进行字幕对齐，比 Whisper 更稳定。
- 字幕使用 Pillow 逐帧绘制（当前句高亮 + 上一句淡化），并直接通过 FFmpeg rawvideo 管道合成视频。
- 不依赖 FFmpeg 的 ass/subtitles/drawtext 滤镜，兼容只带 x264/aac 的精简 FFmpeg 构建。
"""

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
OUTPUT_MP4 = PROJECT_ROOT / "output" / "winter_video.mp4"

FFMPEG_EXE = "ffmpeg"
FFPROBE_EXE = "ffprobe"

# 视频规格
WIDTH, HEIGHT = 1920, 1080
FPS = 24
FONT_NAME = "PingFang SC"  # macOS 常见中文字体
FONT_SIZE = 46
OUTLINE = 2

# Pillow 可直接使用的 RGB 颜色（与 ASS 颜色对应）
RGB_COLORS = {
    "ryoma": {
        "base": (0x4A, 0x90, 0xD9),
        "highlight": (0x6B, 0xB3, 0xFF),
    },
    "yukimura": {
        "base": (0x8B, 0x5C, 0xF6),
        "highlight": (0xA7, 0x8B, 0xFA),
    },
    "narrator": {
        "base": (0xFF, 0xFF, 0xFF),
        "highlight": (0xFF, 0xFF, 0xFF),
    },
}

FONT_CANDIDATES = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]

# 角色颜色（BGR 格式，ASS 使用）
COLORS = {
    "ryoma": {
        "base": "&HD9904A&",      # #4A90D9
        "highlight": "&HFFB36B&",  # #6BB3FF
    },
    "yukimura": {
        "base": "&HF65C8B&",      # #8B5CF6
        "highlight": "&HFA8BA7&",  # #A78BFA
    },
    "narrator": {
        "base": "&HFFFFFF&",      # #FFFFFF
        "highlight": "&HFFFFFF&",  # #FFFFFF
    },
}

ROLE_LABELS = {
    "ryoma": "越前",
    "yukimura": "幸村",
    "narrator": "旁白",
}

# 音频片段播放顺序（与 mix_audiobook.py 中的 ordered_files 一致）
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
    for exe in (FFMPEG_EXE, FFPROBE_EXE):
        if not subprocess.run(["which", exe], stdout=subprocess.DEVNULL).returncode == 0:
            error_exit(f"未找到 {exe}，请先安装 FFmpeg")

    for path in (IMAGE_PATH, TEXT_PATH, AUDIO_WAV):
        if not path.exists():
            error_exit(f"输入文件不存在：{path}")


def parse_text(text_path: Path) -> list[dict[str, Any]]:
    """读取同人文文本，按句子/对话拆分并标记角色。"""
    raw = text_path.read_text(encoding="utf-8")
    lines = [l.strip() for l in raw.splitlines() if l.strip()]

    # 移除标题行，如 【冬天与雪】
    if lines and lines[0].startswith("【"):
        lines = lines[1:]

    segments: list[dict[str, Any]] = []

    def detect_speaker_from_prefix(prefix: str) -> str | None:
        if "幸村" in prefix or "精市" in prefix:
            return "yukimura"
        if "龙马" in prefix or "越前" in prefix:
            return "ryoma"
        return None

    for para in lines:
        quotes = list(re.finditer(r"＂([^＂]*)＂", para))
        if not quotes:
            segments.append({"role": "narrator", "text": para})
            continue

        cursor = 0
        for m in quotes:
            prefix = para[cursor:m.start()]
            quote_text = m.group(1)

            # 引号前的叙述文本作为旁白
            if prefix.strip():
                clean = prefix.strip().rstrip("，。")
                if clean:
                    segments.append({"role": "narrator", "text": clean})

            # 推断说话人：优先看紧邻前缀，否则看上下文
            speaker = detect_speaker_from_prefix(prefix)
            if speaker is None:
                # 向前查找最近出现的角色名
                for prev in reversed(segments):
                    if prev["role"] != "narrator":
                        speaker = prev["role"]
                        break
                    s = detect_speaker_from_prefix(prev["text"])
                    if s:
                        speaker = s
                        break
            if speaker is None:
                speaker = "narrator"

            segments.append({"role": speaker, "text": quote_text})
            cursor = m.end()

        tail = para[cursor:]
        if tail.strip():
            segments.append({"role": "narrator", "text": tail.strip().rstrip("，。")})

    # 校正：根据已知音频顺序，把纯对话段落按 yukimura/ryoma 交替修正
    # 实际音频对话顺序：yukimura, ryoma, yukimura, ryoma, yukimura, ryoma
    dialogue_order = ["yukimura", "ryoma", "yukimura", "ryoma", "yukimura", "ryoma"]
    dialogue_idx = 0
    corrected: list[dict[str, Any]] = []
    for seg in segments:
        if seg["role"] == "narrator":
            corrected.append(seg)
        else:
            if dialogue_idx < len(dialogue_order):
                seg["role"] = dialogue_order[dialogue_idx]
                dialogue_idx += 1
            corrected.append(seg)

    return corrected


def get_wav_duration_ms(wav_path: Path) -> int:
    """使用标准库 wave 读取 wav 时长（毫秒）。"""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        if rate == 0:
            return 0
        return int(frames / rate * 1000)


def get_audio_segments(audio_dir: Path) -> list[dict[str, Any]]:
    """按 mix 顺序读取各语音片段时长。"""
    segments = []
    for fname in AUDIO_ORDER:
        path = audio_dir / fname
        if not path.exists():
            error_exit(f"缺少语音片段：{path}")
        role = "narrator"
        if fname.startswith("ryoma"):
            role = "ryoma"
        elif fname.startswith("yukimura"):
            role = "yukimura"
        segments.append({
            "file": fname,
            "role": role,
            "duration_ms": get_wav_duration_ms(path),
        })
    return segments


def align_text_to_audio(
    text_segments: list[dict[str, Any]],
    audio_segments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """将文本段落与音频片段按顺序对齐，得到时间轴。"""
    if len(text_segments) != len(audio_segments):
        error_exit(
            f"文本段落数（{len(text_segments)}）与音频片段数（{len(audio_segments)}）不一致，"
            "请检查文本或音频"
        )

    events = []
    cursor_ms = 0
    for t_seg, a_seg in zip(text_segments, audio_segments):
        if t_seg["role"] != a_seg["role"]:
            # 允许旁白音频承载对话文本？此处不一致时以音频角色为准
            print(f"⚠️ 角色不一致：文本={t_seg['role']} 音频={a_seg['role']}，使用音频角色")
            role = a_seg["role"]
        else:
            role = t_seg["role"]

        duration_ms = a_seg["duration_ms"]
        events.append({
            "role": role,
            "text": t_seg["text"],
            "start_ms": cursor_ms,
            "end_ms": cursor_ms + duration_ms,
        })
        cursor_ms += duration_ms

    return events


def ms_to_ass_time(ms: int) -> str:
    """毫秒 -> ASS 时间格式 H:MM:SS.cc"""
    hours = ms // 3600000
    minutes = (ms % 3600000) // 60000
    seconds = (ms % 60000) / 1000.0
    return f"{hours}:{minutes:02d}:{seconds:05.2f}"


def escape_ass_text(text: str) -> str:
    """转义 ASS 中的特殊字符。"""
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def generate_ass(events: list[dict[str, Any]], output_path: Path) -> Path:
    """生成 ASS 字幕文件。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "[Script Info]",
        "Title: 冬天与雪",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{FONT_NAME},{FONT_SIZE},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        "0,0,0,0,100,100,0,0,1,2,0,5,20,20,20,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    # 当前句位置：画面中心线下方 15%
    center_x = WIDTH // 2
    current_y = HEIGHT // 2 + int(HEIGHT * 0.15)
    previous_y = HEIGHT // 2 + int(HEIGHT * 0.05)

    for i, ev in enumerate(events):
        role = ev["role"]
        label = ROLE_LABELS.get(role, "旁白")
        display_text = escape_ass_text(f"{label}：{ev['text']}")
        start = ms_to_ass_time(ev["start_ms"])
        end = ms_to_ass_time(ev["end_ms"])

        # 当前句：高亮 + 放大 + 淡入淡出
        color = COLORS[role]["highlight"]
        current_tags = (
            f"{{\\an5\\pos({center_x},{current_y})"
            f"\\fad(300,300)\\fscx105\\fscy105\\1c{color}}}"
        )
        lines.append(
            f"Dialogue: 0,{start},{end},Default,,0,0,0,,{current_tags}{display_text}"
        )

        # 上一句：基础色 + 50% 透明度 + 缩小
        if i > 0:
            prev = events[i - 1]
            prev_role = prev["role"]
            prev_label = ROLE_LABELS.get(prev_role, "旁白")
            prev_text = escape_ass_text(f"{prev_label}：{prev['text']}")
            prev_color = COLORS[prev_role]["base"]
            prev_tags = (
                f"{{\\an5\\pos({center_x},{previous_y})"
                f"\\fad(200,200)\\fscx90\\fscy90\\1c{prev_color}\\1a&H80&}}"
            )
            lines.append(
                f"Dialogue: 0,{start},{end},Default,,0,0,0,,{prev_tags}{prev_text}"
            )

    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"✅ ASS 字幕已生成：{output_path}")
    return output_path


def load_font(size: int) -> ImageFont.FreeTypeFont:
    """加载可用的中文字体。"""
    for path in FONT_CANDIDATES:
        p = Path(path)
        if not p.exists():
            continue
        try:
            # .ttc 字体需要指定索引
            return ImageFont.truetype(str(p), size, index=0)
        except Exception:
            continue
    error_exit("未找到可用的中文字体，请安装 PingFang 或 Heiti 字体")


def load_background(image_path: Path) -> Image.Image:
    """加载背景图并缩放/填充为 1920x1080 的黑色底图。"""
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
    """按最大宽度自动换行。"""
    # 先试整行
    bbox = draw.textbbox((0, 0), text, font=font)
    if bbox[2] - bbox[0] <= max_width:
        return text
    # 逐渐放宽每行字数，优先按标点或空格换行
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


def render_text_layer(
    text: str,
    role: str,
    font: ImageFont.FreeTypeFont,
    highlight: bool,
) -> Image.Image:
    """渲染一行字幕为 RGBA 图层（居中锚点）。"""
    color = RGB_COLORS[role]["highlight" if highlight else "base"]
    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    max_width = int(WIDTH * 0.85)
    wrapped = wrap_text(draw, text, font, max_width)
    draw.multiline_text(
        (WIDTH // 2, HEIGHT // 2),
        wrapped,
        font=font,
        fill=(*color, 255),
        anchor="mm",
        align="center",
        spacing=12,
        stroke_width=OUTLINE,
        stroke_fill=(0, 0, 0, 255),
    )
    return layer


def fade_alpha(progress: float, duration_ms: float, fade_in_ms: float, fade_out_ms: float, peak: float = 1.0) -> float:
    """计算当前进度下的不透明度（0~1）。"""
    fade_in = min(fade_in_ms, duration_ms / 2)
    fade_out = min(fade_out_ms, duration_ms / 2)
    if progress < fade_in and fade_in > 0:
        return peak * (progress / fade_in)
    if progress > duration_ms - fade_out and fade_out > 0:
        return peak * ((duration_ms - progress) / fade_out)
    return peak


def render_frames(
    events: list[dict[str, Any]],
    background: Image.Image,
    output_path: Path,
    audio_path: Path,
) -> None:
    """逐帧渲染并通过 rawvideo 管道交给 FFmpeg 编码。"""
    total_ms = events[-1]["end_ms"] if events else 0
    total_frames = math.ceil(total_ms / 1000.0 * FPS)
    font = load_font(FONT_SIZE)
    small_font = load_font(int(FONT_SIZE * 0.9))

    center_y = HEIGHT // 2 + int(HEIGHT * 0.15)
    previous_y = HEIGHT // 2 + int(HEIGHT * 0.05)

    # 预渲染所有事件的字幕图层，避免每帧重复绘制文字
    current_layers: list[Image.Image] = []
    previous_layers: list[Image.Image] = []
    for i, ev in enumerate(events):
        label = ROLE_LABELS.get(ev["role"], "旁白")
        text = f"{label}：{ev['text']}"
        current_layers.append(render_text_layer(text, ev["role"], font, highlight=True))
        if i > 0:
            prev = events[i - 1]
            prev_label = ROLE_LABELS.get(prev["role"], "旁白")
            prev_text = f"{prev_label}：{prev['text']}"
            previous_layers.append(render_text_layer(prev_text, prev["role"], small_font, highlight=False))
        else:
            previous_layers.append(Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0)))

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

            # 当前句（高亮，位于中下方）
            cur_alpha = fade_alpha(progress, duration, 300, 300, peak=1.0)
            cur_layer = current_layers[ev_idx].copy()
            if cur_alpha < 1.0:
                cur_layer.putalpha(int(cur_alpha * 255))
            frame.paste(cur_layer, (0, 0), cur_layer)

            # 上一句（淡化，位于当前句上方）
            prev_alpha = fade_alpha(progress, duration, 200, 200, peak=0.5)
            prev_layer = previous_layers[ev_idx].copy()
            if prev_alpha < 1.0:
                prev_layer.putalpha(int(prev_alpha * 255))
            else:
                prev_layer.putalpha(128)
            frame.paste(prev_layer, (0, 0), prev_layer)

            # 写回 RGB
            proc.stdin.write(frame.convert("RGB").tobytes())

            if (frame_idx + 1) % FPS == 0:
                sec = (frame_idx + 1) // FPS
                print(f"   已渲染 {sec}s / {total_ms // 1000}s", end="\r")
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


def build_video(
    image_path: Path,
    audio_path: Path,
    ass_path: Path,
    output_path: Path,
    events: list[dict[str, Any]],
) -> Path:
    """调用 Pillow + FFmpeg 合成视频。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    background = load_background(image_path)
    render_frames(events, background, output_path, audio_path)
    return output_path


def save_timeline(events: list[dict[str, Any]], output_path: Path) -> None:
    """保存时间轴 JSON 供检查。"""
    output_path.write_text(
        json.dumps(events, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    print("=" * 50)
    print("双角色同人文有声书视频生成")
    print("=" * 50)

    check_dependencies()

    print("\n1️⃣ 解析文本...")
    text_segments = parse_text(TEXT_PATH)
    print(f"   共解析 {len(text_segments)} 个文本段落")

    print("\n2️⃣ 读取音频片段时长...")
    audio_segments = get_audio_segments(AUDIO_DIR)
    total_ms = sum(s["duration_ms"] for s in audio_segments)
    print(f"   共 {len(audio_segments)} 段音频，总时长 {total_ms / 1000:.2f}s")

    print("\n3️⃣ 对齐文本与音频...")
    events = align_text_to_audio(text_segments, audio_segments)
    timeline_path = PROJECT_ROOT / "output" / "video_timeline.json"
    save_timeline(events, timeline_path)
    print(f"   时间轴已保存：{timeline_path}")

    print("\n4️⃣ 生成 ASS 字幕...")
    ass_path = PROJECT_ROOT / "output" / "winter_video.ass"
    generate_ass(events, ass_path)

    print("\n5️⃣ 合成视频...")
    build_video(IMAGE_PATH, AUDIO_WAV, ass_path, OUTPUT_MP4, events)

    # 可选：清理临时 ass 文件
    # ass_path.unlink(missing_ok=True)

    print("\n🎉 全部完成！")
    print(f"输出文件：{OUTPUT_MP4}")


if __name__ == "__main__":
    main()
