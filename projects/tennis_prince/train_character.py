#!/usr/bin/env python3
"""
角色音色训练入口（占位 / 封装脚本）。

当前项目默认不走训练流程，直接使用已训练好的模型。
如需训练新角色，请按以下步骤操作：

1. 准备素材
   characters/{role}/assets/raw/         # 原始视频/音频
   characters/{role}/assets/cleaned/     # UVR/Demucs 去 BGM 后的切片
   characters/{role}/assets/selected/    # 人工/算法精选的参考切片

2. 运行 GPT-SoVITS 训练
   需要本地已安装 GPT-SoVITS，并进入其 conda/venv 环境：

   # V3 LoRA 训练示例
   python train_v3_lora.py \
       --character ryoma \
       --data_dir characters/ryoma/assets/selected \
       --exp_name ryoma_final_model \
       --lora_rank 32

3. 复制权重到项目目录
   cp -r GPT-SoVITS/logs/ryoma_final_model \
         characters/ryoma/models/ryoma_final_model

4. 更新 config.yaml
   在 tts.gpt_sovits.characters.{role} 下填写 model_dir、ref_audio、ref_text。

本脚本提供了一个最小封装：检查素材目录并打印训练命令，不实际执行训练。
"""

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="角色音色训练入口")
    parser.add_argument("--role", required=True, help="角色名，如 ryoma / yukimura")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parent,
                        help="项目根目录")
    args = parser.parse_args()

    role_dir = args.project_root / "characters" / args.role
    if not role_dir.exists():
        print(f"❌ 角色目录不存在：{role_dir}")
        return 1

    assets = {
        "raw": role_dir / "assets" / "raw",
        "cleaned": role_dir / "assets" / "cleaned",
        "selected": role_dir / "assets" / "selected",
        "models": role_dir / "models",
    }

    print(f"角色：{args.role}")
    for name, path in assets.items():
        status = "✅" if path.exists() else "❌"
        print(f"   {status} {name}: {path}")

    print("\n请确认已安装 GPT-SoVITS 并执行类似以下命令：")
    print(f"   python train_v3_lora.py --character {args.role} "
          f"--data_dir {assets['selected']} "
          f"--exp_name {args.role}_final_model --lora_rank 32")
    print(f"\n训练完成后请将权重复制到：{assets['models']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
