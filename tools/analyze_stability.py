import os
import glob
import numpy as np
from pydub import AudioSegment
from collections import namedtuple

SliceInfo = namedtuple('SliceInfo', ['file', 'duration', 'dbfs', 'variance', 'stability_score'])

def analyze_slice(path, frame_ms=100):
    audio = AudioSegment.from_wav(path)
    # Convert to mono
    if audio.channels > 1:
        audio = audio.set_channels(1)
    
    duration = len(audio) / 1000.0
    dbfs = audio.dBFS
    
    # Frame-level RMS
    samples = np.array(audio.get_array_of_samples(), dtype=np.float64)
    # Normalize to [-1, 1]
    max_val = float(2 ** (audio.sample_width * 8 - 1))
    samples = samples / max_val
    
    frame_len = int(frame_ms * audio.frame_rate / 1000)
    if frame_len == 0:
        frame_len = 1
    
    rms_values = []
    for i in range(0, len(samples), frame_len):
        frame = samples[i:i+frame_len]
        if len(frame) == 0:
            continue
        rms = np.sqrt(np.mean(frame ** 2))
        rms_values.append(rms)
    
    rms_values = np.array(rms_values)
    # Avoid log of zero
    rms_values = np.where(rms_values < 1e-10, 1e-10, rms_values)
    
    # Variance of frame-level energy (RMS^2)
    energy = rms_values ** 2
    variance = np.var(energy)
    
    # Stability score: lower variance = more stable
    # Also penalize very quiet slices
    stability_score = variance + max(0, (-40 - dbfs) / 100)  # penalty for quiet
    
    return SliceInfo(
        file=os.path.basename(path),
        duration=duration,
        dbfs=dbfs,
        variance=variance,
        stability_score=stability_score
    )

def main():
    cleaned_dir = 'cleaned'
    wav_files = sorted(glob.glob(os.path.join(cleaned_dir, '*.wav')))
    
    print(f'Found {len(wav_files)} wav files in {cleaned_dir}/')
    print()
    
    results = []
    for path in wav_files:
        # Skip macOS hidden files
        if os.path.basename(path).startswith('._'):
            continue
        try:
            info = analyze_slice(path)
            results.append(info)
        except Exception as e:
            print(f'Error analyzing {path}: {e}')
    
    # Sort by stability score ascending (most stable first)
    results.sort(key=lambda x: x.stability_score)
    
    print('=== Top 30 most stable slices ===')
    print(f'{"File":<12} {"Duration":>10} {"dBFS":>10} {"Variance":>15} {"Score":>12}')
    print('-' * 70)
    for info in results[:30]:
        print(f'{info.file:<12} {info.duration:>10.3f}s {info.dbfs:>10.2f} {info.variance:>15.6e} {info.stability_score:>12.6e}')
    
    print()
    print('=== Recommended 15-20 most stable slices ===')
    # Take top 20, but ensure total duration >= 5 minutes and count >= 30? User asks for 15-20
    recommended = results[:20]
    print(f'{"File":<12} {"Duration":>10} {"dBFS":>10} {"Variance":>15} {"Score":>12}')
    print('-' * 70)
    total_duration = 0
    for info in recommended:
        print(f'{info.file:<12} {info.duration:>10.3f}s {info.dbfs:>10.2f} {info.variance:>15.6e} {info.stability_score:>12.6e}')
        total_duration += info.duration
    
    print()
    print(f'Total recommended slices: {len(recommended)}')
    print(f'Total duration: {total_duration:.2f}s = {total_duration/60:.2f}min')
    print(f'Duration >= 5 minutes: {"YES" if total_duration >= 300 else "NO"}')
    print(f'Count >= 30: {"YES" if len(recommended) >= 30 else "NO"}')
    
    # Save list
    os.makedirs('cleaned_best', exist_ok=True)
    for info in recommended:
        src = os.path.join(cleaned_dir, info.file)
        dst = os.path.join('cleaned_best', info.file)
        audio = AudioSegment.from_wav(src)
        audio.export(dst, format='wav')
    print()
    print(f'Copied {len(recommended)} slices to cleaned_best/')

if __name__ == '__main__':
    main()
