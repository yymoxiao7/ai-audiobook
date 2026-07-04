"""
audiobook-engine: 同人文有声书生成引擎。

包含三个主要阶段：
- Stage 1: 角色声音训练（人声分离、VAD、ASR、GPT-SoVITS 训练）
- Stage 2: 文本解析（LLM 解析、场景/情绪/音效匹配）
- Stage 3: 语音合成与混音（TTS 推理、动态时间轴、多轨道混音）
"""

__version__ = "0.1.0"
