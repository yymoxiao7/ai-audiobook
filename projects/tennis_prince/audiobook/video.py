"""
视频生成模块。

- 静态背景图 + Pillow 逐帧绘制字幕
- 每个时间段只显示一条字幕
- 字幕位于画面底部，水平居中、多行内部居中
- 使用 FFmpeg rawvideo 管道合成，不依赖 ass/drawtext 滤镜
"""

import math
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


class VideoError(Exception):
    """视频合成相关异常。"""


def _load_font(size: int, candidates: list[str]) -> ImageFont.FreeTypeFont:
    """加载可用的中文字体。"""
    for path in candidates:
        p = Path(path)
        if not p.exists():
            continue
        try:
            return ImageFont.truetype(str(p), size, index=0)
        except Exception:
            continue
    raise VideoError("未找到可用的中文字体，请安装 PingFang 或 Heiti 字体")


def _load_background(image_path: Path, width: int, height: int) -> Image.Image:
    """加载背景图并等比缩放填充。"""
    img = Image.open(image_path).convert("RGB")
    src_w, src_h = img.size
    scale = min(width / src_w, height / src_h)
    new_w, new_h = int(src_w * scale), int(src_h * scale)
    img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    background = Image.new("RGB", (width, height), (0, 0, 0))
    offset = ((width - new_w) // 2, (height - new_h) // 2)
    background.paste(img, offset)
    return background


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> str:
    """按最大宽度自动换行。"""
    import textwrap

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


def _render_text_layer(
    text: str,
    role: str,
    font: ImageFont.FreeTypeFont,
    width: int,
    height: int,
    bottom_margin: int,
    max_text_width_ratio: float,
    outline: int,
    colors: dict[str, tuple[int, int, int]],
) -> Image.Image:
    """渲染字幕图层（带半透明底框，提升在浅色背景上的可读性）。"""
    color = colors.get(role, (255, 255, 255))
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    max_width = int(width * max_text_width_ratio)
    wrapped = _wrap_text(draw, text, font, max_width)
    lines = wrapped.splitlines()

    ascent, descent = font.getmetrics()
    line_height = ascent + descent
    line_spacing = 12
    total_height = len(lines) * line_height + max(0, len(lines) - 1) * line_spacing
    base_y = height - bottom_margin - total_height

    # 计算文本块包围盒，用于绘制底框
    line_widths = [
        draw.textbbox((0, 0), line, font=font)[2]
        - draw.textbbox((0, 0), line, font=font)[0]
        for line in lines
    ]
    text_block_width = max(line_widths) if line_widths else 0
    padding_x = 30
    padding_y = 16
    box_left = width // 2 - text_block_width // 2 - padding_x
    box_right = width // 2 + text_block_width // 2 + padding_x
    box_top = base_y - padding_y
    box_bottom = base_y + total_height + padding_y

    # 半透明黑色圆角底框
    draw.rounded_rectangle(
        [box_left, box_top, box_right, box_bottom],
        radius=16,
        fill=(0, 0, 0, 160),
    )

    for i, line in enumerate(lines):
        y = base_y + i * (line_height + line_spacing) + line_height // 2
        draw.text(
            (width // 2, y),
            line,
            font=font,
            fill=(*color, 255),
            anchor="mm",
            stroke_width=outline,
            stroke_fill=(0, 0, 0, 255),
        )
    return layer


def _fade_alpha(progress_ms: float, duration_ms: float, fade_in_ms: float, fade_out_ms: float) -> float:
    """计算淡入淡出透明度。"""
    fade_in = min(fade_in_ms, duration_ms / 2)
    fade_out = min(fade_out_ms, duration_ms / 2)
    if progress_ms < fade_in and fade_in > 0:
        return progress_ms / fade_in
    if progress_ms > duration_ms - fade_out and fade_out > 0:
        return (duration_ms - progress_ms) / fade_out
    return 1.0


def render_video(
    events: list[dict[str, Any]],
    image_path: Path,
    audio_path: Path,
    output_path: Path,
    config: dict[str, Any],
) -> Path:
    """渲染最终视频。"""
    video_cfg = config.get("video", {})
    width = video_cfg.get("width", 1920)
    height = video_cfg.get("height", 1080)
    fps = video_cfg.get("fps", 24)
    font_size = video_cfg.get("font_size", 46)
    bottom_margin = int(height * video_cfg.get("bottom_margin_ratio", 0.05))
    max_text_width_ratio = video_cfg.get("max_text_width_ratio", 0.85)
    outline = video_cfg.get("outline", 2)
    fade_in_ms = video_cfg.get("fade_in_ms", 300)
    fade_out_ms = video_cfg.get("fade_out_ms", 300)
    preset = video_cfg.get("preset", "fast")
    crf = video_cfg.get("crf", 18)

    roles = config.get("roles", {})
    colors = {k: tuple(v["color"]) for k, v in roles.items()}
    labels = {k: v["label"] for k, v in roles.items()}

    font_candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    font = _load_font(font_size, font_candidates)

    total_ms = events[-1]["end_ms"] if events else 0
    total_frames = math.ceil(total_ms / 1000.0 * fps)

    # 预渲染字幕图层（RGBA，透明背景）
    layers = []
    for ev in events:
        label = labels.get(ev["role"], "旁白")
        text = f"{label}：{ev['text']}"
        layers.append(
            _render_text_layer(
                text,
                ev["role"],
                font,
                width,
                height,
                bottom_margin,
                max_text_width_ratio,
                outline,
                colors,
            )
        )

    # 预先把背景图缩放到输出分辨率，避免 FFmpeg 以原图分辨率决定输出大小
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        bg_path = Path(tmp.name)
    _load_background(image_path, width, height).save(bg_path, "PNG")

    # 使用两个输入：
    # 0: 静态背景图（loop，已缩放为 1920x1080）
    # 1: 字幕透明 overlay（rawvideo rgba，来自 Python 管道）
    # 2: 音频
    cmd = [
        "ffmpeg",
        "-y",
        "-loop", "1",
        "-framerate", str(fps),
        "-i", str(bg_path),
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{width}x{height}",
        "-pix_fmt", "rgba",
        "-r", str(fps),
        "-i", "-",
        "-i", str(audio_path),
        "-filter_complex", "[0:v][1:v]overlay=0:0[v]",
        "-map", "[v]",
        "-map", "2:a:0",
        "-c:v", video_cfg.get("video_codec", "libx264"),
        "-preset", preset,
        "-crf", str(crf),
        "-pix_fmt", "yuv420p",
        # 关闭 B-Frame + 关闭自适应量化，避免字幕淡入淡出时背景被反复重编码而闪烁
        "-bf", "0",
        "-aq-mode", "0",
        "-c:a", video_cfg.get("audio_codec", "aac"),
        "-b:a", video_cfg.get("audio_bitrate", "192k"),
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
        try:
            for frame_idx in range(total_frames):
                t_ms = int(frame_idx * 1000 / fps)
                ev_idx = 0
                for i, ev in enumerate(events):
                    if ev["start_ms"] <= t_ms < ev["end_ms"]:
                        ev_idx = i
                        break
                    if t_ms >= ev["end_ms"] and i == len(events) - 1:
                        ev_idx = i

                ev = events[ev_idx]
                progress = t_ms - ev["start_ms"]
                duration = ev["end_ms"] - ev["start_ms"]

                alpha = _fade_alpha(progress, duration, fade_in_ms, fade_out_ms)
                layer = layers[ev_idx].copy()
                if alpha < 1.0:
                    layer.putalpha(int(alpha * 255))

                proc.stdin.write(layer.tobytes())

                if (frame_idx + 1) % fps == 0:
                    sec = (frame_idx + 1) // fps
                    print(f"   已渲染 {sec}s / {total_ms // 1000}s", end="\r")
        except BrokenPipeError:
            pass
        finally:
            stdout, _ = proc.communicate()
        print()

        if proc.returncode != 0:
            if stdout:
                print(stdout.decode("utf-8", errors="ignore"))
            raise VideoError("FFmpeg 视频合成失败")

        print(f"✅ 视频导出完成：{output_path}")
    finally:
        bg_path.unlink(missing_ok=True)
    return output_path
