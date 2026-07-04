"""LLM 文本解析模块。

基于已有经验：使用 SiliconFlow 提供的 DeepSeek API，将同人文文本解析为
带角色、情绪、场景、音效、BGM 的结构化 JSON 脚本。
"""

import json
import logging
import os
from typing import Any

import requests

logger = logging.getLogger(__name__)


class LLMParser:
    """基于大语言模型的同人文解析器。"""

    DEFAULT_SYSTEM_PROMPT = """你是一位专业的有声书制作助手。请将用户提供的中文同人文解析为结构化的 JSON 对象，用于后续语音合成与混音。

输出必须是一个合法 JSON，包含以下字段：
- title: 故事标题
- segments: 段落数组，每个元素包含：
  - id: 段落序号（从 1 开始）
  - type: "narration"（旁白）或 "dialogue"（对话）
  - character: 角色 ID（如 ryoma / yukimura），旁白使用 narrator
  - text: 中文原文
  - ja_text: 日语译文（适合配音）
  - emotion: 情绪标签，如 calm / romantic / melancholic / tense / gentle / exciting
  - scene_tags: 场景标签数组，如 ["雪", "室内"]
  - action_tags: 动作标签数组，如 ["推门", "脚步声"]
  - sfx: 需要添加的音效标签数组
  - speed: 语速倍数，旁白建议 0.85，对话建议 1.0
- bgm: 推荐的 BGM 情绪标签

注意：只输出 JSON，不要任何解释或 Markdown 代码块。"""

    def __init__(self, config: dict):
        """
        Args:
            config: LLM 配置字典，通常来自 pipeline.yaml 的 llm 节点。
        """
        self.base_url = config.get("base_url", "https://api.siliconflow.cn/v1")
        self.model = config.get("model", "deepseek-chat")
        self.api_key = config.get("api_key") or os.environ.get("SILICONFLOW_API_KEY")
        self.temperature = config.get("temperature", 0.6)
        self.max_tokens = config.get("max_tokens", 4096)

        if not self.api_key:
            raise ValueError("LLM API key 未配置，请设置 pipeline.yaml 中的 llm.api_key 或环境变量 SILICONFLOW_API_KEY")

    def _post(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        """调用聊天补全 API。"""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        url = f"{self.base_url}/chat/completions"
        response = requests.post(url, headers=headers, json=payload, timeout=120)
        response.raise_for_status()
        return response.json()

    def parse_story(self, raw_text: str, character_hints: dict | None = None) -> dict:
        """将同人文文本解析为结构化脚本。

        Args:
            raw_text: 同人文原文。
            character_hints: 可选的角色映射提示，如 {"越前龙马": "ryoma", "幸村": "yukimura"}。

        Returns:
            结构化 JSON 字典。
        """
        hints = json.dumps(character_hints or {}, ensure_ascii=False)
        user_prompt = f"角色映射提示：{hints}\n\n原文：\n{raw_text}"

        messages = [
            {"role": "system", "content": self.DEFAULT_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        logger.info("调用 LLM 解析故事，模型：%s", self.model)
        data = self._post(messages)
        content = data["choices"][0]["message"]["content"]

        # 去除可能的 Markdown 代码块
        content = content.strip()
        if content.startswith("```"):
            content = "\n".join(content.split("\n")[1:])
        if content.endswith("```"):
            content = content[:-3].strip()

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            logger.error("LLM 返回内容不是合法 JSON：\n%s", content)
            raise ValueError("LLM 解析结果 JSON 解码失败") from exc

        logger.info("故事解析完成：%s 段", len(parsed.get("segments", [])))
        return parsed
