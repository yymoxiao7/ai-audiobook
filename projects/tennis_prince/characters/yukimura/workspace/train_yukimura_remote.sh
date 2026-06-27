#!/usr/bin/env bash
set -e

# ============================================================
# yukimura 远程训练脚本（由 train_character.py 自动生成）
# 运行环境：AutoDL /root/GPT-SoVITS
# ============================================================

BASE_DIR=/root/GPT-SoVITS
SLICES_DIR=$BASE_DIR/selected_yukimura
EXP_NAME=yukimura
OPT_DIR=$BASE_DIR/logs/$EXP_NAME
EXP_DIR=$OPT_DIR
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
export version=v3
export is_half=True
export HF_ENDPOINT=https://hf-mirror.com

export BASE_DIR SLICES_DIR EXP_NAME OPT_DIR EXP_DIR CONFIG_DIR
export BERT_PRETRAINED CNHUBERT_PRETRAINED PRETRAINED_S2G PRETRAINED_S2D PRETRAINED_S1
export S2_CONFIG_SRC S2_CONFIG S1_CONFIG_SRC S1_CONFIG

mkdir -p $OPT_DIR $CONFIG_DIR $BASE_DIR/logs/s2/$EXP_NAME $BASE_DIR/logs/s1/$EXP_NAME $OPT_DIR/logs_s2_v3

# 清理之前可能存在的中间文件
rm -rf $OPT_DIR/3-bert $OPT_DIR/4-cnhubert $OPT_DIR/6-name2semantic-0.tsv $OPT_DIR/2-name2text-0.txt $OPT_DIR/2-name2text.txt
rm -rf $BASE_DIR/logs/s1/$EXP_NAME/ckpt $BASE_DIR/logs/s2/$EXP_NAME/*

INP_TEXT=$OPT_DIR/yukimura.list

# 如果列表不存在，先跑 ASR
cd $BASE_DIR
if [ ! -f "$INP_TEXT" ]; then
    echo "===== ASR annotation (paraformer backend) ====="
    $PYTHON run_asr.py -i $SLICES_DIR -o $OPT_DIR -l ja -b paraformer
    mv $OPT_DIR/slices.list $INP_TEXT
fi

echo "===== Step 1/5: BERT feature extraction ====="
export inp_text=$INP_TEXT
export inp_wav_dir=$SLICES_DIR
export exp_name=$EXP_NAME
export opt_dir=$OPT_DIR
export i_part=0
export all_parts=1
export bert_pretrained_dir=$BERT_PRETRAINED
$PYTHON GPT_SoVITS/prepare_datasets/1-get-text.py

echo "===== Step 2/5: Combine 2-name2text ====="
cat $OPT_DIR/2-name2text-0.txt > $OPT_DIR/2-name2text.txt

echo "===== Step 3/5: HuBERT feature extraction ====="
export inp_text=$INP_TEXT
export inp_wav_dir=$SLICES_DIR
export exp_name=$EXP_NAME
export opt_dir=$OPT_DIR
export i_part=0
export all_parts=1
export cnhubert_base_dir=$CNHUBERT_PRETRAINED
$PYTHON GPT_SoVITS/prepare_datasets/2-get-hubert-wav32k.py

echo "===== Step 4/5: Semantic token extraction ====="
export inp_text=$INP_TEXT
export exp_name=$EXP_NAME
export opt_dir=$OPT_DIR
export i_part=0
export all_parts=1
export pretrained_s2G=$PRETRAINED_S2G
export s2config_path=$S2_CONFIG_SRC
$PYTHON GPT_SoVITS/prepare_datasets/3-get-semantic.py

echo "===== Step 5/5: Create configs and launch training ====="
$PYTHON - <<PYEOF
import json, yaml, os

src = os.environ['S2_CONFIG_SRC']
dst = os.environ['S2_CONFIG']
with open(src, 'r') as f:
    cfg = json.load(f)
cfg['train']['batch_size'] = 16
cfg['train']['gpu_numbers'] = '0'
cfg['train']['save_every_epoch'] = 5
cfg['train']['if_save_latest'] = True
cfg['train']['if_save_every_weights'] = True
cfg['train']['pretrained_s2G'] = os.environ['PRETRAINED_S2G']
cfg['train']['pretrained_s2D'] = os.environ['PRETRAINED_S2D']
cfg['data']['exp_dir'] = os.environ['EXP_DIR']
cfg['model']['version'] = 'v3'
cfg['name'] = os.environ['EXP_NAME']
cfg['save_weight_dir'] = f"{os.environ['BASE_DIR']}/logs/s2/{os.environ['EXP_NAME']}"
cfg['s2_ckpt_dir'] = f"logs/s2/{os.environ['EXP_NAME']}"
# LoRA 配置（仅在 V3 且启用时生效）
cfg['model']['if_lora_v3'] = true
cfg['model']['lora_rank'] = 32
with open(dst, 'w') as f:
    json.dump(cfg, f, indent=2)
print('s2 config saved to', dst)

src = os.environ['S1_CONFIG_SRC']
dst = os.environ['S1_CONFIG']
with open(src, 'r') as f:
    cfg = yaml.safe_load(f)
cfg['train']['batch_size'] = 16
cfg['train']['if_save_latest'] = True
cfg['train']['if_save_every_weights'] = True
cfg['train']['half_weights_save_dir'] = f"{os.environ['BASE_DIR']}/logs/s1/{os.environ['EXP_NAME']}"
cfg['train']['exp_name'] = os.environ['EXP_NAME']
cfg['output_dir'] = f"{os.environ['BASE_DIR']}/logs/s1/{os.environ['EXP_NAME']}"
cfg['train_semantic_path'] = f"{os.environ['EXP_DIR']}/6-name2semantic-0.tsv"
cfg['train_phoneme_path'] = f"{os.environ['EXP_DIR']}/2-name2text.txt"
cfg['pretrained_s1'] = os.environ['PRETRAINED_S1']
with open(dst, 'w') as f:
    yaml.dump(cfg, f, default_flow_style=False, allow_unicode=True)
print('s1 config saved to', dst)
PYEOF

cd $BASE_DIR
echo "===== Launch training ====="
nohup $PYTHON GPT_SoVITS/s2_train.py --config $S2_CONFIG --pretrain $PRETRAINED_S2G > $OPT_DIR/s2_train.log 2>&1 &
echo $! > $OPT_DIR/s2_train.pid
sleep 5
nohup $PYTHON GPT_SoVITS/s1_train.py --config_file $S1_CONFIG > $OPT_DIR/s1_train.log 2>&1 &
echo $! > $OPT_DIR/s1_train.pid

echo "Training launched. PIDs:"
echo "s2: $(cat $OPT_DIR/s2_train.pid)"
echo "s1: $(cat $OPT_DIR/s1_train.pid)"
echo ""
echo "查看日志："
echo "  tail -f $OPT_DIR/s2_train.log"
echo "  tail -f $OPT_DIR/s1_train.log"
