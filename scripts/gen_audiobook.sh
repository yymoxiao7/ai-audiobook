#!/bin/bash
set -e
OUT_DIR=/tmp/audiobook
mkdir -p "$OUT_DIR"
LOG="$OUT_DIR/gen_log.txt"
echo "=== Audiobook generation started at $(date) ===" > "$LOG"

# Common env
cd /root/GPT-SoVITS
export version=v2 is_half=True HF_ENDPOINT=https://hf-mirror.com
PYTHON=/root/miniconda3/bin/python
CLI=GPT_SoVITS/inference_cli.py

# Models
RYOMA_GPT=/root/GPT-SoVITS/models/ryoma_local/yueqianlongma-e20.ckpt
RYOMA_SOVITS=/root/GPT-SoVITS/models/ryoma_local/yueqianlongma_e100_s1000.pth
YUKI_GPT=/root/GPT-SoVITS/logs/s1/yukimura_selected/ckpt/infer_epoch99.ckpt
YUKI_SOVITS=/root/GPT-SoVITS/logs/yukimura_selected/logs_s2_v2/G_infer.pth

# References
RYOMA_REF=/tmp/refs_asr/ryoma_ref.wav
YUKI_DIALOG_REF=/tmp/refs_asr/yukimura_dialog_ref.wav
YUKI_NARR_REF=/tmp/refs_asr/yukimura_narr_ref.wav

# Reference texts
printf '%s' '今はテニスが先でしょハッピーバレンタイン' > /tmp/ref_ryoma.txt
printf '%s' 'これは少し押し置きをしなければならないようだね俺からテニスを取ったら何も残らないテニスは' > /tmp/ref_yuki_dialog.txt
printf '%s' '資格などない今回はサンディグジュペリさん' > /tmp/ref_yuki_narr.txt

TARGET_NORMAL=/tmp/target_normal.txt
TARGET_SLOW=/tmp/target_slow.txt
printf '%s' 'テニスという戦いの中で、私は常に最善の一手を探し続けている。勝利は必然の結果だ。' > "$TARGET_NORMAL"

# Helper to generate one file
generate() {
    name=$1
    gpt=$2
    sovits=$3
    ref_audio=$4
    ref_text=$5
    target_text_file=$6
    speed=$7
    start=$(date +%s)
    tmp_wav="$OUT_DIR/${name}_tmp.wav"
    out_wav="$OUT_DIR/${name}.wav"

    echo "--- Generating $name (speed=$speed) ---" >> "$LOG"
    $PYTHON "$CLI" \
        --gpt_model "$gpt" \
        --sovits_model "$sovits" \
        --ref_audio "$ref_audio" \
        --ref_text "$ref_text" \
        --ref_language 日文 \
        --target_text "$target_text_file" \
        --target_language 日文 \
        --output_path "$OUT_DIR"
    mv "$OUT_DIR/output.wav" "$tmp_wav"

    if echo "$speed" | grep -q '^0\.85$'; then
        ffmpeg -y -i "$tmp_wav" -filter:a "atempo=0.85" -ar 24000 -ac 1 "$out_wav" >> "$LOG" 2>&1
    else
        ffmpeg -y -i "$tmp_wav" -ar 24000 -ac 1 "$out_wav" >> "$LOG" 2>&1
    fi
    rm -f "$tmp_wav"

    end=$(date +%s)
    dur=$(ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "$out_wav")
    size=$(stat -c '%s' "$out_wav")
    echo "$name elapsed=$((end-start))s duration=${dur}s size=${size}bytes" >> "$LOG"
}

# Narrator segments (Yukimura, slow speed)
printf '%s' '最近、寒波が襲ってきて、もう何日も雪が降り続いている。' > "$TARGET_SLOW"
generate narrator_001 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' 'リョーマは厚い部屋着を着て、書斎で菊丸や切原たちとゲームをしている。' > "$TARGET_SLOW"
generate narrator_002 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' '一局が終わったところで、幸村がドアを開けて入ってきた。彼はダウンジャケットを着ており、出かけるつもりのようだ。' > "$TARGET_SLOW"
generate narrator_003 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' '二人は並んでゆっくりと街を歩いていた。雪が大きくて寒すぎるせいか、道の積雪は厚く、真っ白だった。' > "$TARGET_SLOW"
generate narrator_004 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' 'リョーマは遊び心が湧き、ぴょんぴょん跳ねながら雪の上に足跡を刻んでいく。' > "$TARGET_SLOW"
generate narrator_005 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' '幸村も興味深そうに彼を見つめ、足取りはリョーマの速度に合わせて少し速くなり、手に持った傘は常にリョーマの方へ傾けていた。' > "$TARGET_SLOW"
generate narrator_006 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' 'しばらくして、幸村は彼の手を取り、自然に握ってポケットに入れた。' > "$TARGET_SLOW"
generate narrator_007 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' 'リョーマはやっと止まり、振り返って二人で歩いてきた道の跡を満足そうに見た。' > "$TARGET_SLOW"
generate narrator_008 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' '幸村は微笑んだ。' > "$TARGET_SLOW"
generate narrator_009 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' 'リョーマはもう一方の手で彼の肩の雪を払い、その言葉を聞いて、不思議そうに彼を見た。' > "$TARGET_SLOW"
generate narrator_010 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' 'リョーマは握られていた手を引き、幸村の目の前に伸ばし、必死に自分の薬指の指輪を見せようとした。' > "$TARGET_SLOW"
generate narrator_011 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' '幸村は少し驚いて、笑いながら「うん」と言い、彼の手を取り返して唇に軽くキスし、再び握りしめた。' > "$TARGET_SLOW"
generate narrator_012 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

printf '%s' '二人は並んで遠くへ歩いていった。雪の上には、二列の並んだ足跡が残っていた。' > "$TARGET_SLOW"
generate narrator_013 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_NARR_REF" /tmp/ref_yuki_narr.txt "$TARGET_SLOW" 0.85

# Ryoma lines (normal speed)
printf '%s' '俺も一緒に行く。' > "$TARGET_NORMAL"
generate ryoma_001 "$RYOMA_GPT" "$RYOMA_SOVITS" "$RYOMA_REF" /tmp/ref_ryoma.txt "$TARGET_NORMAL" 1.0

printf '%s' '見て、二人の足跡だけだ。' > "$TARGET_NORMAL"
generate ryoma_002 "$RYOMA_GPT" "$RYOMA_SOVITS" "$RYOMA_REF" /tmp/ref_ryoma.txt "$TARGET_NORMAL" 1.0

printf '%s' 'でも精市、俺たちは本来、一緒に白髪になるんだろ？ほら、指輪。' > "$TARGET_NORMAL"
generate ryoma_003 "$RYOMA_GPT" "$RYOMA_SOVITS" "$RYOMA_REF" /tmp/ref_ryoma.txt "$TARGET_NORMAL" 1.0

# Yukimura lines (normal speed)
printf '%s' 'リョーマ、スーパーに食べ物を買いに行くんだけど、何か欲しいものはある？' > "$TARGET_NORMAL"
generate yukimura_001 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_DIALOG_REF" /tmp/ref_yuki_dialog.txt "$TARGET_NORMAL" 1.0

printf '%s' '手が冷たくなってるよ、もう遊ぶのはやめよう。' > "$TARGET_NORMAL"
generate yukimura_002 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_DIALOG_REF" /tmp/ref_yuki_dialog.txt "$TARGET_NORMAL" 1.0

printf '%s' 'この前、ちょうどいい言葉を見つけたんだ。「共に雪を浴びれば、白髪も共に」という意味の詩さ。' > "$TARGET_NORMAL"
generate yukimura_003 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_DIALOG_REF" /tmp/ref_yuki_dialog.txt "$TARGET_NORMAL" 1.0

printf '%s' 'その意気だ。私も負けない。' > "$TARGET_NORMAL"
generate yukimura_004 "$YUKI_GPT" "$YUKI_SOVITS" "$YUKI_DIALOG_REF" /tmp/ref_yuki_dialog.txt "$TARGET_NORMAL" 1.0

echo "=== Audiobook generation finished at $(date) ===" >> "$LOG"
ls -lh "$OUT_DIR"/*.wav >> "$LOG"
