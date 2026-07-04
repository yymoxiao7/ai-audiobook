"""运行日志与数据血缘记录。"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .utils import ensure_dir


def create_run(runs_dir: Path) -> tuple[str, Path]:
    """
    创建一次运行的日志目录。

    Returns:
        (run_id, run_dir)
    """
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    run_dir = ensure_dir(runs_dir / run_id)
    return run_id, run_dir


def write_run_log(
    run_dir: Path,
    run_id: str,
    config: dict[str, Any],
    segments: list[dict[str, Any]],
    translation: dict[str, Any] | None,
    tts_files: list[Path],
    mix_info: dict[str, Any],
    subtitle_info: dict[str, Any],
    video_path: Path,
    errors: list[str] | None = None,
) -> Path:
    """写入本次运行的完整血缘日志。"""
    log = {
        "run_id": run_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "config": _sanitize_config(config),
        "segments": segments,
        "translation": translation,
        "tts_files": [str(p) for p in tts_files],
        "mix": mix_info,
        "subtitle": subtitle_info,
        "output_video": str(video_path),
        "errors": errors or [],
    }
    log_path = run_dir / "run.json"
    log_path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return log_path


def _sanitize_config(config: dict[str, Any]) -> dict[str, Any]:
    """删除配置中的 API Key 等敏感字段，并把 Path 转为字符串。"""

    def _convert(value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, dict):
            return {key: _convert(val) for key, val in value.items() if not key.startswith("_")}
        if isinstance(value, list):
            return [_convert(v) for v in value]
        return value

    # 注意：需要先做一次浅拷贝避免修改原配置
    safe: dict[str, Any] = {}
    for k, v in config.items():
        if k.startswith("_"):
            continue
        safe[k] = _convert(v)

    # 单独把 API Key 打码（即使它藏在 _api_key 里）
    if "translation" in safe and isinstance(safe["translation"], dict):
        tcfg = safe["translation"]
        if "_api_key" in tcfg:
            tcfg["_api_key"] = "***"
    return safe
