import argparse
import os
import glob
import shutil
import numpy as np
from pydub import AudioSegment
from collections import namedtuple

SliceInfo = namedtuple('SliceInfo', ['file', 'duration', 'dbfs', 'variance', 'stability_score'])

DEFAULT_CLEANED_DIR = 'cleaned'
DEFAULT_BEST_DIR = 'cleaned_best'
DEFAULT_TOP_N = 30
DEFAULT_SELECTED_LIST = 'cleaned_best_selected.txt'


def analyze_slice(path, frame_ms=100):
    audio = AudioSegment.from_wav(path)
    if audio.channels > 1:
        audio = audio.set_channels(1)
    duration = len(audio) / 1000.0
    dbfs = audio.dBFS
    samples = np.array(audio.get_array_of_samples(), dtype=np.float64)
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
    rms_values = np.where(rms_values < 1e-10, 1e-10, rms_values)
    energy = rms_values ** 2
    variance = np.var(energy)
    stability_score = variance + max(0, (-40 - dbfs) / 100)
    return SliceInfo(file=os.path.basename(path), duration=duration, dbfs=dbfs, variance=variance, stability_score=stability_score)


def select_best_slices(
    cleaned_dir: str,
    best_dir: str,
    top_n: int = DEFAULT_TOP_N,
    selected_list_path: str | None = DEFAULT_SELECTED_LIST,
):
    wav_files = sorted(glob.glob(os.path.join(cleaned_dir, '*.wav')))
    results = []
    for path in wav_files:
        if os.path.basename(path).startswith('._'):
            continue
        try:
            results.append(analyze_slice(path))
        except Exception as e:
            print(f'Error analyzing {path}: {e}')
    results.sort(key=lambda x: x.stability_score)
    top_slices = results[:top_n]

    print(f'Found {len(results)} valid slices, selecting top {top_n} most stable.')
    print()
    print('=== Top slices ===')
    print(f'{"#":<4} {"File":<12} {"Duration":>10} {"dBFS":>10} {"Variance":>15}')
    print('-' * 55)
    total_duration = 0
    for i, info in enumerate(top_slices, 1):
        print(f'{i:<4} {info.file:<12} {info.duration:>10.3f}s {info.dbfs:>10.2f} {info.variance:>15.6e}')
        total_duration += info.duration

    print()
    print(f'Total selected: {len(top_slices)}')
    print(f'Total duration: {total_duration:.2f}s = {total_duration/60:.2f}min')
    print(f'Duration >= 5 minutes: {"YES" if total_duration >= 300 else "NO"}')
    print(f'Count >= 30: {"YES" if len(top_slices) >= 30 else "NO"}')

    # Copy to best_dir
    if os.path.exists(best_dir):
        shutil.rmtree(best_dir)
    os.makedirs(best_dir)
    for info in top_slices:
        src = os.path.join(cleaned_dir, info.file)
        dst = os.path.join(best_dir, info.file)
        shutil.copy2(src, dst)
    print()
    print(f'Copied {len(top_slices)} slices to {best_dir}/')

    # Save list for training
    if selected_list_path:
        with open(selected_list_path, 'w') as f:
            for info in top_slices:
                f.write(info.file + '\n')
        print(f'Saved selected list to {selected_list_path}')


def main():
    parser = argparse.ArgumentParser(description="切片稳定性分析并挑选最优切片")
    parser.add_argument("-i", "--input", type=str, default=DEFAULT_CLEANED_DIR, help=f"输入清洗后切片目录（默认：{DEFAULT_CLEANED_DIR}）")
    parser.add_argument("-o", "--output", type=str, default=DEFAULT_BEST_DIR, help=f"输出精选切片目录（默认：{DEFAULT_BEST_DIR}）")
    parser.add_argument("-n", "--top-n", type=int, default=DEFAULT_TOP_N, help=f"精选切片数量（默认：{DEFAULT_TOP_N}）")
    parser.add_argument("--list", type=str, default=DEFAULT_SELECTED_LIST, help=f"输出精选列表路径（默认：{DEFAULT_SELECTED_LIST}）")
    args = parser.parse_args()

    select_best_slices(
        cleaned_dir=args.input,
        best_dir=args.output,
        top_n=args.top_n,
        selected_list_path=args.list,
    )


if __name__ == '__main__':
    main()
