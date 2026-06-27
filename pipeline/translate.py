#!/usr/bin/env python3
"""
翻译模块：中文 → 日语

- 使用 SiliconFlow / OpenAI 兼容 API
- 保护网球术语，翻译后恢复
- 支持翻译缓存
"""

import hashlib
import json
import os
from pathlib import Path

import requests

from pipeline.config_loader import resolve_path
from pipeline.terms_dict import protect_terms, restore_terms


DEFAULT_SYSTEM_PROMPT = """你是一位精通中文和日语的翻译助手，正在将《网球王子》同人文翻译成自然流畅的日语口语。

要求：
1. 目标语言为日语。
2. 保留角色的口吻和个性：{display_name} 的说话风格。
3. 输出自然口语，避免过于书面化。
4. 专有名词、招式名、角色名、学校名会预先替换为占位符，请保留占位符不要翻译。
5. 段落中可能包含 __TERM_XXX__ 占位符，直接保留，不要修改。
"""


def _make_cache_key(text: str, character: str, model: str) -> str:
    raw = f"{character}:{model}:{text}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def _load_cache(cache_file: Path) -> dict:
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_cache(cache_file: Path, cache: dict) -> None:
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


def translate_paragraph(
    text: str,
    character: str,
    display_name: str,
    model: str,
    api_key: str,
    base_url: str = "https://api.siliconflow.cn/v1",
    system_prompt: str | None = None,
    cache: dict | None = None,
) -> str:
    """
    翻译单个段落，使用缓存避免重复调用 API。
    """
    if not text.strip():
        return ""

    cache_key = _make_cache_key(text, character, model)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    # 保护术语
    protected, placeholders = protect_terms(text)

    if system_prompt is None:
        system_prompt = DEFAULT_SYSTEM_PROMPT.format(display_name=display_name)

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": protected},
        ],
        "temperature": 0.6,
        "max_tokens": 2048,
    }

    url = f"{base_url}/chat/completions"
    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    translated = data["choices"][0]["message"]["content"].strip()

    # 恢复术语
    result = restore_terms(translated, placeholders)

    if cache is not None:
        cache[cache_key] = result

    return result


def translate_text(
    text: str,
    config: dict,
    progress_callback=None,
) -> str:
    """
    翻译整篇中文文本为日语。

    Args:
        text: 中文原文
        config: 合并后的角色配置
        progress_callback: 可选回调，接收 (current, total)

    Returns:
        日语译文
    """
    translation_cfg = config.get("translation", {})
    api_key_env = translation_cfg.get("api_key_env", "SILICONFLOW_API_KEY")
    api_key = os.environ.get(api_key_env)
    if not api_key:
        raise ValueError(f"请先设置环境变量：{api_key_env}")

    model = translation_cfg.get("model", "deepseek-ai/DeepSeek-V2.5")
    base_url = translation_cfg.get("base_url", "https://api.siliconflow.cn/v1")
    cache_file = resolve_path(translation_cfg.get("cache_file", "pipeline/translate_cache.json"))
    cache = _load_cache(cache_file)

    character = config.get("name", "character")
    display_name = config.get("display_name", character)
    system_prompt = translation_cfg.get("system_prompt")

    # 按段落切分
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    translated_paragraphs = []
    total = len(paragraphs)

    for i, para in enumerate(paragraphs, 1):
        translated = translate_paragraph(
            text=para,
            character=character,
            display_name=display_name,
            model=model,
            api_key=api_key,
            base_url=base_url,
            system_prompt=system_prompt,
            cache=cache,
        )
        translated_paragraphs.append(translated)
        if progress_callback:
            progress_callback(i, total)

    _save_cache(cache_file, cache)
    return "\n\n".join(translated_paragraphs)


if __name__ == "__main__":
    import sys

    from pipeline.config_loader import load_config

    if len(sys.argv) < 3:
        print("用法：python pipeline/translate.py <character> <中文文本>")
        sys.exit(1)

    cfg = load_config(sys.argv[1])
    text = sys.argv[2]
    print(translate_text(text, cfg))
