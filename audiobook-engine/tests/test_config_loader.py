"""配置加载模块测试。"""

import os
from pathlib import Path

import pytest

from src.utils.config_loader import load_pipeline_config, load_story_config, resolve_path


def test_project_root():
    """项目根目录应指向 audiobook-engine 目录。"""
    root = resolve_path(".")
    assert (root / "config" / "pipeline.yaml").exists()


def test_load_pipeline_config():
    """pipeline.yaml 应能正常加载并包含关键节点。"""
    cfg = load_pipeline_config()
    assert "pipeline" in cfg
    assert "tts" in cfg["pipeline"]
    assert "mixing" in cfg["pipeline"]
    assert "characters" in cfg["pipeline"]


def test_env_interpolation(monkeypatch):
    """环境变量占位符应被正确替换。"""
    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-key")
    cfg = load_pipeline_config()
    assert cfg["pipeline"]["llm"]["api_key"] == "test-key"
