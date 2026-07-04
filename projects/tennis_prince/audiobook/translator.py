"""
翻译模块：中→日（默认关闭，中文输出直接透传）。

支持：
- 术语库注入（YAML 文件）
- DeepSeek-V3 via SiliconFlow API
- API 失败时回退到原文
"""

import os
import re
from pathlib import Path
from typing import Any

import requests
import yaml


class TranslationError(Exception):
    """翻译相关异常。"""


class Translator:
    """简单翻译器封装。"""

    def __init__(self, config: dict[str, Any]):
        self.cfg = config.get("translation", {})
        self.terms = self._load_terms()

    def _load_terms(self) -> dict[str, str]:
        """加载术语库。"""
        terms_file = self.cfg.get("terms_file")
        if not terms_file or not Path(terms_file).exists():
            return {}
        data = yaml.safe_load(Path(terms_file).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
        return {}

    def should_translate(self) -> bool:
        """判断是否需要翻译。"""
        src = self.cfg.get("source_language", "zh")
        tgt = self.cfg.get("target_language", "zh")
        return src != tgt and self.cfg.get("backend")

    def translate_segments(self, segments: list[dict[str, Any]]) -> dict[str, Any]:
        """
        批量翻译片段。

        Returns:
            {
              "source_language": ...,
              "target_language": ...,
              "backend": ...,
              "segments": [{"role", "source", "translated", "emotion", "scene"}, ...],
              "missing_terms": ["未命中术语", ...]
            }
        """
        if not self.should_translate():
            return {
                "source_language": self.cfg.get("source_language", "zh"),
                "target_language": self.cfg.get("target_language", "zh"),
                "backend": "identity",
                "segments": [
                    {
                        "role": s["role"],
                        "source": s["text"],
                        "translated": s["text"],
                        "emotion": s.get("emotion", "calm"),
                        "scene": s.get("scene", "general"),
                    }
                    for s in segments
                ],
                "missing_terms": [],
            }

        backend = self.cfg.get("backend")
        if backend in ("deepseek", "siliconflow"):
            return self._translate_with_api(segments)

        raise TranslationError(f"不支持的翻译后端：{backend}")

    def _translate_with_api(self, segments: list[dict[str, Any]]) -> dict[str, Any]:
        """调用 SiliconFlow / DeepSeek API 翻译。"""
        api_key = self.cfg.get("_api_key") or os.environ.get(self.cfg.get("api_key_env", "SILICONFLOW_API_KEY"))
        if not api_key:
            raise TranslationError("未设置翻译 API Key，请配置环境变量 SILICONFLOW_API_KEY")

        api_base = self.cfg.get("api_base", "https://api.siliconflow.cn/v1")
        model = self.cfg.get("model", "deepseek-ai/DeepSeek-V3")
        src_lang = self.cfg.get("source_language", "zh")
        tgt_lang = self.cfg.get("target_language", "ja")

        # 构建带术语库前缀的 prompt
        term_lines = [f"{k}: {v}" for k, v in self.terms.items()]
        term_block = "术语表（优先使用）：\n" + "\n".join(term_lines) if term_lines else ""
        full_text = "\n".join(f"[{i+1}] {s['text']}" for i, s in enumerate(segments))
        prompt = (
            f"请将以下中文{src_lang.upper()}文本翻译成日文{tgt_lang.upper()}。"
            "保持角色对话语气自然，仅返回翻译后的文本，每行保持 [编号] 前缀。\n"
            f"{term_block}\n\n{full_text}"
        )

        try:
            resp = requests.post(
                f"{api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": self.cfg.get("temperature", 0.6),
                    "max_tokens": self.cfg.get("max_tokens", 2048),
                },
                timeout=120,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
        except Exception as exc:
            raise TranslationError(f"翻译 API 请求失败：{exc}") from exc

        translated_map = {}
        for line in content.splitlines():
            m = re.match(r"\[(\d+)\]\s*(.+)", line.strip())
            if m:
                translated_map[int(m.group(1))] = m.group(2).strip()

        result_segments = []
        missing_terms = []
        for i, s in enumerate(segments):
            text = s["text"]
            translated = translated_map.get(i + 1, text)
            # 检查术语是否命中
            for src_term in self.terms:
                if src_term in text and self.terms[src_term] not in translated:
                    missing_terms.append(src_term)
            result_segments.append({
                "role": s["role"],
                "source": text,
                "translated": translated,
                "emotion": s.get("emotion", "calm"),
                "scene": s.get("scene", "general"),
            })

        return {
            "source_language": src_lang,
            "target_language": tgt_lang,
            "backend": backend,
            "segments": result_segments,
            "missing_terms": list(set(missing_terms)),
        }
