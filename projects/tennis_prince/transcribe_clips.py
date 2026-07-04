#!/usr/bin/env python3
import json
import wave
from pathlib import Path
import whisper

model = whisper.load_model("medium")
audio_dir = Path("audio/winter")
files = sorted(audio_dir.glob("*.wav"))
results = []
for f in files:
    wf = wave.open(str(f), "rb")
    dur = wf.getnframes() / wf.getframerate()
    wf.close()
    r = model.transcribe(str(f), language="zh", verbose=False)
    results.append({"file": f.name, "duration": dur, "text": r["text"]})
    print(f"{f.name:20s} {dur:6.2f}s | {r['text']}")

out = Path("output/whisper_source_clips.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nSaved to {out}")
