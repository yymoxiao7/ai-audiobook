from pydub import AudioSegment
import os
from pathlib import Path

# 基于脚本位置推导项目根目录，避免硬编码个人本地路径
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
voice_dir = str(REPO_ROOT / "projects" / "tennis_prince" / "audio" / "winter")
assets_dir = str(REPO_ROOT / "projects" / "audio_assets")
output_dir = str(REPO_ROOT / "projects" / "tennis_prince" / "output")
output_path = os.path.join(output_dir, "winter_audiobook_v2.wav")

os.makedirs(output_dir, exist_ok=True)

# Correct scene order
ordered_files = [
    "narrator_001.wav",
    "narrator_002.wav",
    "narrator_003.wav",
    "yukimura_001.wav",
    "ryoma_001.wav",
    "narrator_004.wav",
    "narrator_005.wav",
    "narrator_006.wav",
    "narrator_007.wav",
    "narrator_008.wav",
    "ryoma_002.wav",
    "narrator_009.wav",
    "yukimura_002.wav",
    "narrator_010.wav",
    "yukimura_003.wav",
    "narrator_011.wav",
    "ryoma_003.wav",
    "narrator_012.wav",
    "narrator_013.wav",
]

segments = []
positions = []
cursor = 0
for fname in ordered_files:
    path = os.path.join(voice_dir, fname)
    seg = AudioSegment.from_wav(path)
    segments.append(seg)
    positions.append(cursor)
    cursor += len(seg)

dialogue = AudioSegment.empty()
for seg in segments:
    dialogue += seg

asset_files = os.listdir(assets_dir)
print("素材文件:", asset_files)

# Match Chinese filenames
def find_contains(keywords):
    for f in asset_files:
        low = f.lower()
        if any(k in low for k in keywords):
            return os.path.join(assets_dir, f)
    return None

door_path = find_contains(["开门", "door", "open"])
footstep_path = find_contains(["雪声", "foot", "step", "snow"])
bgm_path = find_contains(["校园言情", "bgm", "music"])

# Overlay door open when Yukimura enters (narrator_003 start)
door_pos = positions[ordered_files.index("narrator_003.wav")]
if door_path:
    door = AudioSegment.from_wav(door_path)
    door = door - 5
    print(f"推门声位置: {door_pos}ms")
    dialogue = dialogue.overlay(door, position=door_pos)

# Overlay snow/footsteps multiple times from 25s, every 8s, covering full length
if footstep_path:
    foot = AudioSegment.from_file(footstep_path)
    foot = foot - 12
    for foot_pos in range(25000, len(dialogue), 8000):
        dialogue = dialogue.overlay(foot, position=foot_pos)
        print(f"雪声位置: {foot_pos}ms")

# BGM loop with fade in/out
final = dialogue
if bgm_path:
    bgm = AudioSegment.from_file(bgm_path)
    bgm = bgm - 20
    bgm_loop = AudioSegment.empty()
    while len(bgm_loop) < len(final):
        bgm_loop += bgm
    bgm_loop = bgm_loop[:len(final)]
    bgm_loop = bgm_loop.fade_in(3000).fade_out(5000)
    final = final.overlay(bgm_loop)

final.export(output_path, format="wav", parameters=["-ar", "24000", "-ac", "1"])

print(f"✅ 输出完成: {output_path}")
print(f"📊 时长: {len(final)/1000:.1f}秒")
print(f"📊 文件大小: {os.path.getsize(output_path)/1024:.1f}KB")
