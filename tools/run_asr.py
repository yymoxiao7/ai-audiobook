import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tools.asr.funasr_asr import execute_asr

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input_folder", type=str, required=True)
    parser.add_argument("-o", "--output_folder", type=str, required=True)
    parser.add_argument("-l", "--language", type=str, default="zh")
    parser.add_argument("-b", "--backend", type=str, default="paraformer")
    args = parser.parse_args()
    execute_asr(
        input_folder=args.input_folder,
        output_folder=args.output_folder,
        model_size="large",
        language=args.language,
        backend=args.backend,
    )
