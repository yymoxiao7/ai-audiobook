"""日志配置工具。"""

import logging
import sys
from pathlib import Path


def setup_logging(
    name: str = "audiobook_engine",
    level: int = logging.INFO,
    log_file: Path | None = None,
) -> logging.Logger:
    """配置并返回一个使用统一格式的 logger。

    Args:
        name: Logger 名称。
        level: 日志级别。
        log_file: 可选的日志文件路径；如果提供则同时写入文件。

    Returns:
        配置好的 logger 实例。
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 避免重复添加 handler
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger
