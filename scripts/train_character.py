#!/usr/bin/env python3
"""
角色训练流水线入口

用法：
    python train_character.py --character yukimura
    python train_character.py --character yukimura --force              # 强制重做所有步骤
    python train_character.py --character yukimura --from-step asr      # 从指定步骤开始

流程：
    1. 初始化目录
    2. 从 raw/ 提取/合并音频
    3. 切片
    4. 人声分离（BGM 去除）
    5. 切片质量检查
    6. 稳定性分析，挑选精选切片
    7. ASR 标注
    8. 打包训练数据
    9. 生成远程训练脚本
"""

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from pydub import AudioSegment

# 脚本位于 scripts/，仓库根目录是其父目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.config_loader import load_config


TOOLS_DIR = PROJECT_ROOT / "tools"


def log(msg: str) -> None:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}")


class Tee:
    """同时将输出写入控制台和日志文件"""

    def __init__(self, *files):
        self.files = files

    def write(self, data: str) -> None:
        for f in self.files:
            f.write(data)
            f.flush()

    def flush(self) -> None:
        for f in self.files:
            f.flush()


def resolve_path(path: str) -> Path:
    p = Path(path)
    if p.is_absolute():
        return p
    return PROJECT_ROOT / p


def load_state(state_path: Path) -> dict:
    if state_path.exists():
        with open(state_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def mark_done(state: dict, step: str) -> None:
    state[step] = {
        "status": "done",
        "timestamp": datetime.datetime.now().isoformat(),
    }


def mark_failed(state: dict, step: str, error: str) -> None:
    state[step] = {
        "status": "failed",
        "error": error,
        "timestamp": datetime.datetime.now().isoformat(),
    }


def run_cmd(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    log(f"执行：{' '.join(cmd)}")
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd or PROJECT_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
        if result.returncode != 0 and check:
            log(result.stdout)
            raise subprocess.CalledProcessError(result.returncode, cmd, output=result.stdout)
        return result
    except FileNotFoundError as e:
        raise RuntimeError(f"命令未找到：{cmd[0]}。请确认已安装该工具。") from e


def get_paths(config: dict) -> dict:
    char_dir = resolve_path(config["assets"]["raw_dir"]).parent.parent
    return {
        "char_dir": char_dir,
        "assets": {
            "raw_dir": resolve_path(config["assets"]["raw_dir"]),
            "cleaned_dir": resolve_path(config["assets"]["cleaned_dir"]),
            "selected_dir": resolve_path(config["assets"]["selected_dir"]),
            "subset_dir": resolve_path(config["assets"]["subset_dir"]),
        },
        "workspace": char_dir / "workspace",
    }


def step_init(config: dict, paths: dict, state: dict) -> None:
    """检查并创建必要目录"""
    ws = paths["workspace"]
    char_dir = paths["char_dir"]
    for key in ["raw_dir", "cleaned_dir", "selected_dir", "subset_dir"]:
        p = paths["assets"][key]
        p.mkdir(parents=True, exist_ok=True)
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "logs").mkdir(parents=True, exist_ok=True)
    (char_dir / "log").mkdir(parents=True, exist_ok=True)

    raw_files = list(paths["assets"]["raw_dir"].glob("*"))
    raw_files = [f for f in raw_files if f.is_file() and not f.name.startswith(".")]
    if not raw_files:
        raise FileNotFoundError(
            f"请将原始素材放入 {paths['assets']['raw_dir']} 后再运行训练"
        )
    log(f"发现 {len(raw_files)} 个原始素材文件")


def step_extract_and_merge(config: dict, paths: dict, state: dict) -> None:
    """从视频/音频中提取音频并合并"""
    raw_dir = paths["assets"]["raw_dir"]
    raw_files = sorted(
        [f for f in raw_dir.iterdir() if f.is_file() and not f.name.startswith(".")]
    )
    if not raw_files:
        raise FileNotFoundError(f"{raw_dir} 中没有素材文件")

    merged_path = paths["workspace"] / "merged.wav"

    segments: list[AudioSegment] = []
    for f in raw_files:
        log(f"加载素材：{f.name}")
        try:
            audio = AudioSegment.from_file(str(f))
            if audio.channels > 1:
                audio = audio.set_channels(1)
            if audio.frame_rate != 24000:
                audio = audio.set_frame_rate(24000)
            segments.append(audio)
        except Exception as e:
            raise RuntimeError(f"无法加载素材 {f.name}：{e}") from e

    log("合并音频...")
    merged = sum(segments[1:], segments[0])
    merged.export(merged_path, format="wav")
    log(f"合并完成：{merged_path}，时长 {len(merged) / 1000:.2f}s")


def step_slice(config: dict, paths: dict, state: dict) -> None:
    """音频切片"""
    merged_path = paths["workspace"] / "merged.wav"
    slices_dir = paths["workspace"] / "slices"
    slices_dir.mkdir(parents=True, exist_ok=True)

    cfg = config["training"]
    run_cmd([
        sys.executable,
        str(TOOLS_DIR / "slice_audio.py"),
        "-i", str(merged_path),
        "-o", str(slices_dir),
        "--min-duration", str(int(cfg.get("min_slice_duration", 3) * 1000)),
        "--max-duration", str(int(cfg.get("max_slice_duration", 15) * 1000)),
        "--target-duration", str(int(cfg.get("target_slice_duration", 10) * 1000)),
    ])


def step_clean(config: dict, paths: dict, state: dict) -> None:
    """人声分离"""
    slices_dir = paths["workspace"] / "slices"
    cleaned_dir = paths["assets"]["cleaned_dir"]

    run_cmd([
        sys.executable,
        str(TOOLS_DIR / "clean_slices.py"),
        "-i", str(slices_dir),
        "-o", str(cleaned_dir),
    ])


def step_check(config: dict, paths: dict, state: dict) -> None:
    """切片质量检查"""
    cleaned_dir = paths["assets"]["cleaned_dir"]
    cfg = config["training"]
    result = run_cmd([
        sys.executable,
        str(TOOLS_DIR / "check_slices.py"),
        "-i", str(cleaned_dir),
        "--min-duration", str(cfg.get("min_slice_duration", 3.0)),
        "--max-duration", str(cfg.get("max_slice_duration", 15.0)),
    ])
    log(result.stdout)


def step_select(config: dict, paths: dict, state: dict) -> None:
    """挑选精选切片：自动稳定性分析，或按用户提供的手动列表"""
    cleaned_dir = paths["assets"]["cleaned_dir"]
    selected_dir = paths["assets"]["selected_dir"]
    selected_list = paths["workspace"] / "selected_list.txt"
    manual_list = config["training"].get("manual_list_path")

    if manual_list:
        manual_list_path = resolve_path(manual_list)
        if not manual_list_path.exists():
            raise FileNotFoundError(f"手动筛选列表不存在：{manual_list_path}")
        log(f"使用手动筛选列表：{manual_list_path}")
        run_cmd([
            sys.executable,
            str(TOOLS_DIR / "select_by_list.py"),
            "-i", str(cleaned_dir),
            "-o", str(selected_dir),
            "-l", str(manual_list_path),
        ])
        # 同步复制一份到 workspace 供后续参考
        shutil.copy2(manual_list_path, selected_list)
    else:
        top_n = config["training"].get("top_n_selected", 30)
        log(f"使用稳定性分析自动挑选 Top {top_n}")
        run_cmd([
            sys.executable,
            str(TOOLS_DIR / "analyze_stability_30.py"),
            "-i", str(cleaned_dir),
            "-o", str(selected_dir),
            "-n", str(top_n),
            "--list", str(selected_list),
        ])


def step_asr(config: dict, paths: dict, state: dict) -> None:
    """ASR 标注"""
    selected_dir = paths["assets"]["selected_dir"]
    language = config.get("source_language", "ja")

    try:
        run_cmd([
            sys.executable,
            str(TOOLS_DIR / "run_asr.py"),
            "-i", str(selected_dir),
            "-o", str(selected_dir),
            "-l", language,
            "-b", "paraformer",
        ])
        # run_asr 输出文件名为 slices.list，重命名为 {name}.list
        src = selected_dir / "slices.list"
        dst = selected_dir / f"{config['name']}.list"
        if src.exists():
            shutil.move(str(src), str(dst))
            log(f"ASR 列表保存为：{dst}")
    except Exception as e:
        log(f"本地 ASR 失败（可能是缺少 funasr 环境）：{e}")
        log("ASR 步骤将放到远程训练脚本中执行")
        raise


def step_package(config: dict, paths: dict, state: dict) -> None:
    """打包训练数据"""
    selected_dir = paths["assets"]["selected_dir"]
    package_path = paths["workspace"] / f"{config['name']}_training_package.tar.gz"

    with tarfile.open(package_path, "w:gz") as tar:
        tar.add(selected_dir, arcname="selected")
    log(f"训练数据包：{package_path}")


def generate_remote_script(config: dict, paths: dict) -> Path:
    """生成远程训练脚本"""
    name = config["name"]
    remote = config.get("remote", {})
    training = config.get("training", {})

    base_dir = remote.get("base_dir", "/root/GPT-SoVITS")
    python = remote.get("python", "/root/miniconda3/bin/python")
    exp_name = remote.get("exp_prefix", name)
    sovits_epochs = training.get("sovits_epochs", 100)
    gpt_epochs = training.get("gpt_epochs", 20)
    batch_size = training.get("batch_size", 16)
    save_every = training.get("save_every_epoch", 5)
    version = training.get("version", "v2")
    use_lora = training.get("use_lora", False)
    lora_rank = training.get("lora_rank", 32)

    ws = paths["workspace"]
    script_path = ws / f"train_{name}_remote.sh"

    script = f"""#!/usr/bin/env bash
set -e

# ============================================================
# {name} 远程训练脚本（由 train_character.py 自动生成）
# 运行环境：AutoDL /root/GPT-SoVITS
# ============================================================

BASE_DIR={base_dir}
SLICES_DIR=$BASE_DIR/selected_{name}
EXP_NAME={exp_name}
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

PYTHON={python}
export PYTHONPATH=$BASE_DIR/GPT_SoVITS:$BASE_DIR
export CUDA_VISIBLE_DEVICES=0
export _CUDA_VISIBLE_DEVICES=0
export version={version}
export is_half=True
export HF_ENDPOINT=https://hf-mirror.com

export BASE_DIR SLICES_DIR EXP_NAME OPT_DIR EXP_DIR CONFIG_DIR
export BERT_PRETRAINED CNHUBERT_PRETRAINED PRETRAINED_S2G PRETRAINED_S2D PRETRAINED_S1
export S2_CONFIG_SRC S2_CONFIG S1_CONFIG_SRC S1_CONFIG

mkdir -p $OPT_DIR $CONFIG_DIR $BASE_DIR/logs/s2/$EXP_NAME $BASE_DIR/logs/s1/$EXP_NAME $OPT_DIR/logs_s2_{version}

# 清理之前可能存在的中间文件
rm -rf $OPT_DIR/3-bert $OPT_DIR/4-cnhubert $OPT_DIR/6-name2semantic-0.tsv $OPT_DIR/2-name2text-0.txt $OPT_DIR/2-name2text.txt
rm -rf $BASE_DIR/logs/s1/$EXP_NAME/ckpt $BASE_DIR/logs/s2/$EXP_NAME/*

INP_TEXT=$OPT_DIR/{name}.list

# 如果列表不存在，先跑 ASR
cd $BASE_DIR
if [ ! -f "$INP_TEXT" ]; then
    echo "===== ASR annotation (paraformer backend) ====="
    $PYTHON run_asr.py -i $SLICES_DIR -o $OPT_DIR -l {config.get('source_language', 'ja')} -b paraformer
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
cfg['train']['batch_size'] = {batch_size}
cfg['train']['gpu_numbers'] = '0'
cfg['train']['save_every_epoch'] = {save_every}
cfg['train']['if_save_latest'] = True
cfg['train']['if_save_every_weights'] = True
cfg['train']['pretrained_s2G'] = os.environ['PRETRAINED_S2G']
cfg['train']['pretrained_s2D'] = os.environ['PRETRAINED_S2D']
cfg['data']['exp_dir'] = os.environ['EXP_DIR']
cfg['model']['version'] = '{version}'
cfg['name'] = os.environ['EXP_NAME']
cfg['save_weight_dir'] = f"{{os.environ['BASE_DIR']}}/logs/s2/{{os.environ['EXP_NAME']}}"
cfg['s2_ckpt_dir'] = f"logs/s2/{{os.environ['EXP_NAME']}}"
# LoRA 配置（仅在 V3 且启用时生效）
cfg['model']['if_lora_v3'] = {str(use_lora).lower()}
cfg['model']['lora_rank'] = {lora_rank}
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
cfg['train']['half_weights_save_dir'] = f"{{os.environ['BASE_DIR']}}/logs/s1/{{os.environ['EXP_NAME']}}"
cfg['train']['exp_name'] = os.environ['EXP_NAME']
cfg['output_dir'] = f"{{os.environ['BASE_DIR']}}/logs/s1/{{os.environ['EXP_NAME']}}"
cfg['train_semantic_path'] = f"{{os.environ['EXP_DIR']}}/6-name2semantic-0.tsv"
cfg['train_phoneme_path'] = f"{{os.environ['EXP_DIR']}}/2-name2text.txt"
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
"""

    script_path.write_text(script, encoding="utf-8")
    script_path.chmod(0o755)
    log(f"远程训练脚本已生成：{script_path}")
    return script_path


def step_remote_script(config: dict, paths: dict, state: dict) -> None:
    """生成远程训练脚本"""
    generate_remote_script(config, paths)


STEP_FUNCTIONS = {
    "init": step_init,
    "extract": step_extract_and_merge,
    "slice": step_slice,
    "clean": step_clean,
    "check": step_check,
    "select": step_select,
    "asr": step_asr,
    "package": step_package,
    "remote": step_remote_script,
}

STEP_ORDER = ["init", "extract", "slice", "clean", "check", "select", "asr", "package", "remote"]


def setup_logging(char_dir: Path) -> Path:
    """设置训练日志输出到 character/log/ 目录"""
    log_dir = char_dir / "log"
    log_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file_path = log_dir / f"train_{timestamp}.log"
    return log_file_path


def save_train_log(
    config: dict,
    paths: dict,
    state: dict,
    log_file_path: Path,
    success: bool = True,
) -> Path:
    """保存训练运行元信息到 character/log/"""
    name = config["name"]
    display_name = config.get("display_name", name)
    timestamp = datetime.datetime.now()
    timestamp_str = timestamp.strftime("%Y%m%d_%H%M%S")
    test_id = f"{name}_{timestamp_str}"

    completed_steps = [s for s, v in state.items() if isinstance(v, dict) and v.get("status") == "done"]
    failed_steps = [s for s, v in state.items() if isinstance(v, dict) and v.get("status") == "failed"]

    training_cfg = config.get("training", {})
    remote_cfg = config.get("remote", {})

    meta = {
        "run_id": test_id,
        "character": name,
        "display_name": display_name,
        "framework": training_cfg.get("framework", "gpt-sovits"),
        "version": training_cfg.get("version", "v2"),
        "timestamp": timestamp.isoformat(),
        "status": "success" if success else "failed",
        "completed_steps": completed_steps,
        "failed_steps": failed_steps,
        "parameters": {
            "sovits_epochs": training_cfg.get("sovits_epochs"),
            "gpt_epochs": training_cfg.get("gpt_epochs"),
            "batch_size": training_cfg.get("batch_size"),
            "learning_rate": training_cfg.get("learning_rate"),
            "save_every_epoch": training_cfg.get("save_every_epoch"),
            "use_lora": training_cfg.get("use_lora"),
            "lora_rank": training_cfg.get("lora_rank"),
            "min_slice_duration": training_cfg.get("min_slice_duration"),
            "max_slice_duration": training_cfg.get("max_slice_duration"),
            "target_slice_duration": training_cfg.get("target_slice_duration"),
            "top_n_selected": training_cfg.get("top_n_selected"),
        },
        "remote": {
            "host": remote_cfg.get("host"),
            "port": remote_cfg.get("port"),
            "user": remote_cfg.get("user"),
            "base_dir": remote_cfg.get("base_dir"),
        },
        "generated_audios": [],
        "state_file": str(paths["workspace"] / "train_state.json"),
        "training_package": str(paths["workspace"] / f"{name}_training_package.tar.gz"),
        "remote_script": str(paths["workspace"] / f"train_{name}_remote.sh"),
        "log_file": str(log_file_path),
    }

    meta_path = paths["char_dir"] / "log" / f"{test_id}_train.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta_path


def main():
    parser = argparse.ArgumentParser(description="角色训练流水线")
    parser.add_argument("--character", required=True, help="角色名（如 yukimura）")
    parser.add_argument("--force", action="store_true", help="强制重做所有步骤")
    parser.add_argument("--from-step", default=None, help=f"从指定步骤开始，可选：{', '.join(STEP_ORDER)}")
    parser.add_argument("--to-step", default=None, help=f"执行到指定步骤为止，可选：{', '.join(STEP_ORDER)}")
    parser.add_argument("--dry-run", action="store_true", help="只生成远程脚本，不执行本地步骤")
    args = parser.parse_args()

    config = load_config(args.character)
    paths = get_paths(config)
    char_dir = paths["char_dir"]
    log_file_path = setup_logging(char_dir)
    log_file = open(log_file_path, "w", encoding="utf-8")

    original_stdout = sys.stdout
    original_stderr = sys.stderr
    sys.stdout = Tee(original_stdout, log_file)
    sys.stderr = Tee(original_stderr, log_file)

    success = False
    try:
        log(f"训练日志文件：{log_file_path}")

        state_path = paths["workspace"] / "train_state.json"
        state = load_state(state_path)

        if args.force:
            log("--force 已设置，清空状态并重新执行所有步骤")
            state = {}

        if args.from_step and args.from_step not in STEP_ORDER:
            raise ValueError(f"--from-step 必须是以下之一：{', '.join(STEP_ORDER)}")
        if args.to_step and args.to_step not in STEP_ORDER:
            raise ValueError(f"--to-step 必须是以下之一：{', '.join(STEP_ORDER)}")

        start = STEP_ORDER.index(args.from_step) if args.from_step else 0
        end = STEP_ORDER.index(args.to_step) if args.to_step else len(STEP_ORDER) - 1

        if args.dry_run:
            log("--dry-run：跳过本地处理，直接生成远程脚本")
            step_remote_script(config, paths, state)
            mark_done(state, "remote")
            save_state(state_path, state)
            print_next_steps(config, paths)
            success = True
            return

        for step in STEP_ORDER[start:end + 1]:
            if step in state and state[step].get("status") == "done" and not args.from_step:
                log(f"步骤 [{step}] 已完成，跳过")
                continue

            log(f">>> 开始步骤：{step}")
            try:
                STEP_FUNCTIONS[step](config, paths, state)
                mark_done(state, step)
                save_state(state_path, state)
                log(f"步骤 [{step}] 完成")
            except Exception as e:
                mark_failed(state, step, str(e))
                save_state(state_path, state)
                log(f"❌ 步骤 [{step}] 失败：{e}")
                log(f"修复问题后，可运行：python train_character.py --character {args.character} --from-step {step}")
                sys.exit(1)

        log("✅ 本地流水线完成")
        print_next_steps(config, paths)
        success = True
    finally:
        meta_path = save_train_log(config, paths, load_state(state_path), log_file_path, success=success)
        if success:
            log(f"训练元信息已保存：{meta_path}")
        sys.stdout = original_stdout
        sys.stderr = original_stderr
        log_file.close()


def print_next_steps(config: dict, paths: dict) -> None:
    name = config["name"]
    ws = paths["workspace"]
    remote_script = ws / f"train_{name}_remote.sh"
    package = ws / f"{name}_training_package.tar.gz"
    remote = config.get("remote", {})

    print("\n" + "=" * 60)
    print("下一步（远程训练）")
    print("=" * 60)
    print(f"1. 将训练数据上传到 AutoDL：")
    print(f"   scp -P {remote.get('port', 37897)} {package} {remote.get('user', 'root')}@{remote.get('host', 'connect.weste.seetacloud.com')}:{remote.get('base_dir', '/root/GPT-SoVITS')}/")
    print(f"2. SSH 登录后解压：")
    print(f"   cd {remote.get('base_dir', '/root/GPT-SoVITS')} && tar -xzf {package.name} && mv selected selected_{name}")
    print(f"3. 运行远程训练脚本：")
    print(f"   bash {remote_script}")
    print(f"4. 训练完成后，模型位于：")
    print(f"   {remote.get('base_dir', '/root/GPT-SoVITS')}/logs/s2/{remote.get('exp_prefix', name)}")
    print(f"   {remote.get('base_dir', '/root/GPT-SoVITS')}/logs/s1/{remote.get('exp_prefix', name)}")
    print("=" * 60)


if __name__ == "__main__":
    main()
