#!/usr/bin/env python3
"""
日语文本切分模块

- 按标点切分
- 每段不超过 max_chars
- 优先在句末标点切分，过长句子在顿号切分
"""

import re


def split_japanese_text(
    text: str,
    max_chars: int = 50,
    split_by: str = "。！？\n",
    secondary_split_by: str = "、",
) -> list[str]:
    """
    将日语文本切分为适合合成的短句。

    Args:
        text: 日语译文
        max_chars: 每段最大字符数
        split_by: 一级切分标点
        secondary_split_by: 二级切分标点（当一级切分后仍过长时使用）

    Returns:
        切分后的文本段列表
    """
    # 统一换行
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 一级切分：按句末标点
    pattern = f"([{re.escape(split_by)}])"
    raw_segments = [s.strip() for s in re.split(pattern, text) if s.strip()]

    # 把标点拼回前一句
    segments = []
    i = 0
    while i < len(raw_segments):
        seg = raw_segments[i]
        if i + 1 < len(raw_segments) and raw_segments[i + 1] in split_by:
            seg = seg + raw_segments[i + 1]
            i += 2
        else:
            i += 1
        segments.append(seg)

    # 二级切分：处理过长句子
    result = []
    for seg in segments:
        if len(seg) <= max_chars:
            result.append(seg)
            continue

        # 按二级标点切分
        sub_pattern = f"([{re.escape(secondary_split_by)}])"
        sub_raw = [s.strip() for s in re.split(sub_pattern, seg) if s.strip()]

        sub_segments = []
        j = 0
        while j < len(sub_raw):
            sub = sub_raw[j]
            if j + 1 < len(sub_raw) and sub_raw[j + 1] in secondary_split_by:
                sub = sub + sub_raw[j + 1]
                j += 2
            else:
                j += 1
            sub_segments.append(sub)

        # 合并相邻短分句，尽量接近 max_chars
        buffer = ""
        for sub in sub_segments:
            if len(buffer) + len(sub) <= max_chars:
                buffer += sub
            else:
                if buffer:
                    result.append(buffer)
                buffer = sub
        if buffer:
            result.append(buffer)

    # 过滤空字符串
    return [s for s in result if s.strip()]


if __name__ == "__main__":
    text = "まだまだだね。今日の準備運動はここまでだ。次は本番だ。"
    segs = split_japanese_text(text, max_chars=20)
    for i, s in enumerate(segs, 1):
        print(f"[{i}] ({len(s)}字) {s}")
