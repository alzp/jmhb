"""日志初始化工具

提供控制台与按天滚动文件日志（保留 7 天），统一格式输出。
"""

import logging
import os
from logging.handlers import TimedRotatingFileHandler
from typing import Optional


def setup_logging(log_dir: str, log_level: str = "INFO") -> logging.Logger:
	"""初始化日志记录器

	- log_dir: 日志目录（自动创建）
	- log_level: 日志级别（INFO/DEBUG/...）
	返回命名为 "trading_app" 的全局 logger。
	"""
	os.makedirs(log_dir, exist_ok=True)
	logger = logging.getLogger("trading_app")
	if logger.handlers:
		# 已初始化时直接复用
		return logger

	logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

	fmt = logging.Formatter(
		"%(asctime)s | %(levelname)s | %(name)s | %(message)s",
		datefmt="%Y-%m-%d %H:%M:%S",
	)

	# 控制台输出
	ch = logging.StreamHandler()
	ch.setFormatter(fmt)
	logger.addHandler(ch)

	# 按天滚动文件，保留 7 天
	fh = TimedRotatingFileHandler(
		filename=os.path.join(log_dir, "app.log"), when="D", interval=1, backupCount=7, encoding="utf-8"
	)
	fh.setFormatter(fmt)
	logger.addHandler(fh)

	logger.debug("Logging initialized")
	return logger
