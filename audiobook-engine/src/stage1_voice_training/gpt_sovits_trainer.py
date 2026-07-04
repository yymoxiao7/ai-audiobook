"""GPT-SoVITS 训练流程封装。

基于已有经验：
1. 准备 BERT / HuBERT / semantic token 特征
2. 根据训练参数生成 s2.json 与 s1.yaml 配置
3. 生成远程训练脚本，在 AutoDL 上启动 s1/s2 训练
"""

import json
import logging
import os
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


class GPTSoVITSTrainer:
    """GPT-SoVITS v2/v3 训练封装。"""

    def __init__(self, config: dict, project_root: Path):
        """
        Args:
            config: 已合并的角色/全局配置。
            project_root: audiobook-engine 项目根目录。
        """
        self.config = config
        self.project_root = project_root
        self.training_cfg = config.get("training", {})
        self.remote_cfg = config.get("remote", {})

    def generate_configs(
        self,
        exp_name: str,
        output_dir: Path,
        s2_src: Path | str,
        s1_src: Path | str,
    ) -> tuple[Path, Path]:
        """生成训练所需的 s2.json 与 s1.yaml 配置文件。

        Returns:
            (s2_config_path, s1_config_path)
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        batch_size = self.training_cfg.get("batch_size", 16)
        save_every = self.training_cfg.get("save_every_epoch", 5)
        version = self.training_cfg.get("version", "v2")
        use_lora = self.training_cfg.get("use_lora", False)
        lora_rank = self.training_cfg.get("lora_rank", 32)

        s2_dst = output_dir / f"s2_{exp_name}.json"
        s1_dst = output_dir / f"s1_{exp_name}.yaml"

        with open(s2_src, "r", encoding="utf-8") as f:
            s2_cfg = json.load(f)
        s2_cfg["train"]["batch_size"] = batch_size
        s2_cfg["train"]["gpu_numbers"] = "0"
        s2_cfg["train"]["save_every_epoch"] = save_every
        s2_cfg["train"]["if_save_latest"] = True
        s2_cfg["train"]["if_save_every_weights"] = True
        s2_cfg["model"]["version"] = version
        s2_cfg["model"]["if_lora_v3"] = bool(use_lora)
        s2_cfg["model"]["lora_rank"] = lora_rank
        s2_cfg["name"] = exp_name
        with open(s2_dst, "w", encoding="utf-8") as f:
            json.dump(s2_cfg, f, indent=2)

        with open(s1_src, "r", encoding="utf-8") as f:
            s1_cfg = yaml.safe_load(f)
        s1_cfg["train"]["batch_size"] = batch_size
        s1_cfg["train"]["if_save_latest"] = True
        s1_cfg["train"]["if_save_every_weights"] = True
        s1_cfg["train"]["exp_name"] = exp_name
        with open(s1_dst, "w", encoding="utf-8") as f:
            yaml.dump(s1_cfg, f, default_flow_style=False, allow_unicode=True)

        logger.info("训练配置已生成：%s, %s", s2_dst, s1_dst)
        return s2_dst, s1_dst

    def generate_remote_script(
        self,
        slices_dir: Path | str,
        exp_name: str,
        output_dir: Path,
        remote_base_dir: str = "/root/GPT-SoVITS",
    ) -> Path:
        """生成在远程 AutoDL 上运行的训练脚本。

        Args:
            slices_dir: 训练切片目录（远程路径或将被上传的本地路径）。
            exp_name: 实验名。
            output_dir: 本地保存脚本的路径。
            remote_base_dir: 远程 GPT-SoVITS 根目录。

        Returns:
            本地训练脚本路径。
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        script_path = output_dir / f"train_{exp_name}_remote.sh"

        cfg = self.config
        batch_size = self.training_cfg.get("batch_size", 16)
        save_every = self.training_cfg.get("save_every_epoch", 5)
        version = self.training_cfg.get("version", "v2")
        language = cfg.get("source_language", "ja")

        script = f"""#!/usr/bin/env bash
set -e

# {exp_name} 远程训练脚本（由 audiobook-engine 自动生成）
BASE_DIR={remote_base_dir}
SLICES_DIR={slices_dir}
EXP_NAME={exp_name}
OPT_DIR=$BASE_DIR/logs/$EXP_NAME
CONFIG_DIR=$BASE_DIR/configs

BERT_PRETRAINED=$BASE_DIR/GPT_SoVITS/pretrained_models/chinese-roberta-wwm-ext-large
CNHUBERT_PRETRAINED=$BASE_DIR/GPT_SoVITS/pretrained_models/chinese-hubert-base
PRETRAINED_S2G=$BASE_DIR/GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s2G2333k.pth
PRETRAINED_S2D=$BASE_DIR/GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s2D2333k.pth
PRETRAINED_S1=$BASE_DIR/GPT_SoVITS/pretrained_models/gsv-v2final-pretrained/s1bert25hz-5kh-longer-epoch=12-step=369668.ckpt
S2_CONFIG_SRC=$BASE_DIR/GPT_SoVITS/configs/s2.json
S2_CONFIG=$CONFIG_DIR/s2_$EXP_NAME.json
S1_CONFIG_SRC=$BASE_DIR/GPT_SoVITS/configs/s1longer-v2.yaml
S1_CONFIG=$CONFIG_DIR/s1_$EXP_NAME.yaml

PYTHON=/root/miniconda3/bin/python
export PYTHONPATH=$BASE_DIR/GPT_SoVITS:$BASE_DIR
export CUDA_VISIBLE_DEVICES=0
export _CUDA_VISIBLE_DEVICES=0
export version={version}
export is_half=True
export HF_ENDPOINT=https://hf-mirror.com

mkdir -p $OPT_DIR $CONFIG_DIR $BASE_DIR/logs/s2/$EXP_NAME $BASE_DIR/logs/s1/$EXP_NAME

rm -rf $OPT_DIR/3-bert $OPT_DIR/4-cnhubert $OPT_DIR/6-name2semantic-0.tsv $OPT_DIR/2-name2text-0.txt $OPT_DIR/2-name2text.txt
rm -rf $BASE_DIR/logs/s1/$EXP_NAME/ckpt $BASE_DIR/logs/s2/$EXP_NAME/*

INP_TEXT=$OPT_DIR/{exp_name}.list

cd $BASE_DIR
if [ ! -f "$INP_TEXT" ]; then
    echo "===== ASR annotation ({language}) ====="
    $PYTHON run_asr.py -i $SLICES_DIR -o $OPT_DIR -l {language} -b paraformer
    mv $OPT_DIR/slices.list $INP_TEXT
fi

echo "===== BERT feature extraction ====="
export inp_text=$INP_TEXT inp_wav_dir=$SLICES_DIR exp_name=$EXP_NAME opt_dir=$OPT_DIR
export i_part=0 all_parts=1 bert_pretrained_dir=$BERT_PRETRAINED
$PYTHON GPT_SoVITS/prepare_datasets/1-get-text.py

cat $OPT_DIR/2-name2text-0.txt > $OPT_DIR/2-name2text.txt

echo "===== HuBERT feature extraction ====="
export cnhubert_base_dir=$CNHUBERT_PRETRAINED
$PYTHON GPT_SoVITS/prepare_datasets/2-get-hubert-wav32k.py

echo "===== Semantic token extraction ====="
export pretrained_s2G=$PRETRAINED_S2G s2config_path=$S2_CONFIG_SRC
$PYTHON GPT_SoVITS/prepare_datasets/3-get-semantic.py

echo "===== Create configs ====="
$PYTHON - <<PYEOF
import json, yaml, os

src = os.environ['S2_CONFIG_SRC']
dst = os.environ['S2_CONFIG']
with open(src, 'r') as f:
    cfg = json.load(f)
cfg['train']['batch_size'] = {batch_size}
cfg['train']['gpu_numbers'] = '0'
cfg['train']['save_every_epoch'] = {save_every}
cfg['train']['if_save_latest'] = True
cfg['train']['if_save_every_weights'] = True
cfg['train']['pretrained_s2G'] = os.environ['PRETRAINED_S2G']
cfg['train']['pretrained_s2D'] = os.environ['PRETRAINED_S2D']
cfg['data']['exp_dir'] = os.environ['OPT_DIR']
cfg['model']['version'] = '{version}'
cfg['name'] = os.environ['EXP_NAME']
with open(dst, 'w') as f:
    json.dump(cfg, f, indent=2)
print('s2 config saved to', dst)

src = os.environ['S1_CONFIG_SRC']
dst = os.environ['S1_CONFIG']
with open(src, 'r') as f:
    cfg = yaml.safe_load(f)
cfg['train']['batch_size'] = {batch_size}
cfg['train']['if_save_latest'] = True
cfg['train']['if_save_every_weights'] = True
cfg['train']['exp_name'] = os.environ['EXP_NAME']
cfg['train_semantic_path'] = f"{{os.environ['OPT_DIR']}}/6-name2semantic-0.tsv"
cfg['train_phoneme_path'] = f"{{os.environ['OPT_DIR']}}/2-name2text.txt"
cfg['pretrained_s1'] = os.environ['PRETRAINED_S1']
with open(dst, 'w') as f:
    yaml.dump(cfg, f, default_flow_style=False, allow_unicode=True)
print('s1 config saved to', dst)
PYEOF

echo "===== Launch training ====="
cd $BASE_DIR
nohup $PYTHON GPT_SoVITS/s2_train.py --config $S2_CONFIG --pretrain $PRETRAINED_S2G > $OPT_DIR/s2_train.log 2>&1 &
echo $! > $OPT_DIR/s2_train.pid
sleep 5
nohup $PYTHON GPT_SoVITS/s1_train.py --config_file $S1_CONFIG > $OPT_DIR/s1_train.log 2>&1 &
echo $! > $OPT_DIR/s1_train.pid

echo "Training launched. PIDs:"
echo "s2: $(cat $OPT_DIR/s2_train.pid)"
echo "s1: $(cat $OPT_DIR/s1_train.pid)"
echo "Logs: tail -f $OPT_DIR/s2_train.log $OPT_DIR/s1_train.log"
"""
        script_path.write_text(script, encoding="utf-8")
        os.chmod(script_path, 0o755)
        logger.info("远程训练脚本已生成：%s", script_path)
        return script_path
