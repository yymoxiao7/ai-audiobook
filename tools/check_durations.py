import soundfile as sf, os
base = '/root/GPT-SoVITS/slices'
for f in sorted(os.listdir(base))[:30]:
    path = os.path.join(base, f)
    try:
        dur = sf.info(path).duration
        print(f, dur)
    except Exception as e:
        print(f, 'err', e)
