"""配置加载

从环境变量与 .env 文件读取系统配置，提供安全的类型转换与默认值。
"""

import os
from dataclasses import dataclass, field
from typing import Optional, List
from dotenv import load_dotenv


load_dotenv()


def _get_env(key: str, default: Optional[str] = None) -> str:
	"""读取环境变量，若不存在则返回默认值（默认空字符串）。"""
	value = os.getenv(key)
	if value is None:
		return default if default is not None else ""
	return value


def _get_float(key: str, default: float) -> float:
	"""将环境变量解析为 float，解析失败时使用默认值。"""
	try:
		return float(_get_env(key, str(default)))
	except ValueError:
		return default


def _get_int(key: str, default: int) -> int:
	"""将环境变量解析为 int，解析失败时使用默认值。"""
	try:
		return int(_get_env(key, str(default)))
	except ValueError:
		return default


def _get_bool(key: str, default: bool) -> bool:
	"""将环境变量解析为 bool（true/yes/on/1 视为 True）。"""
	val = _get_env(key, str(default)).strip().lower()
	return val in {"1", "true", "yes", "y", "on"}


def _get_list(key: str, default: str) -> List[str]:
	"""读取以逗号分隔的列表字符串，并清洗空白。"""
	val = _get_env(key, default)
	return [p.strip() for p in val.split(",") if p.strip()]


@dataclass
class Settings:
	"""应用运行时配置

	包含交易所、订阅地址、REST 兜底、策略与风控参数、日志与密钥等。
	"""
	exchange: str = _get_env("EXCHANGE", "binance")
	symbol: str = _get_env("SYMBOL", "BTCUSDT")
	market_source: str = _get_env("MARKET_SOURCE", "binance")  # binance | okx
	ws_base: str = _get_env("WS_BASE", "wss://stream.binance.com:9443/ws")
	ws_okx_base: str = _get_env("WS_OKX_BASE", "wss://ws.okx.com:8443/ws/v5/public")

	# REST fallback (comma-separated list)
	rest_bases: list[str] = field(default_factory=lambda: _get_list(
		"REST_BASES",
		"https://api.binance.com,https://api1.binance.com,https://api2.binance.com,https://api3.binance.com,https://api-gcp.binance.com",
	))
	rest_provider: str = _get_env("REST_PROVIDER", "binance")  # binance | coingecko
	rest_poll_sec: int = _get_int("REST_POLL_SEC", 2)
	enable_rest_poll: bool = _get_bool("ENABLE_REST_POLL", True)
	enable_mock_price: bool = _get_bool("ENABLE_MOCK_PRICE", False)

	strat_sma_short: int = _get_int("STRAT_SMA_SHORT", 10)
	strat_sma_long: int = _get_int("STRAT_SMA_LONG", 30)

	risk_max_position: float = _get_float("RISK_MAX_POSITION", 0.01)
	risk_min_signal_interval_sec: int = _get_int("RISK_MIN_SIGNAL_INTERVAL_SEC", 2)
	stop_loss_pct: float = _get_float("STOP_LOSS_PCT", 0.02)
	take_profit_pct: float = _get_float("TAKE_PROFIT_PCT", 0.03)

	order_dry_run: bool = _get_bool("ORDER_DRY_RUN", True)
	api_key: str = _get_env("API_KEY", "")
	api_secret: str = _get_env("API_SECRET", "")

	log_dir: str = _get_env("LOG_DIR", "logs")
	log_level: str = _get_env("LOG_LEVEL", "INFO")

	def to_dict(self) -> dict:
		"""以 dict 格式导出，便于对外返回状态。敏感信息不直接暴露。"""
		return {
			"exchange": self.exchange,
			"symbol": self.symbol,
			"market_source": self.market_source,
			"ws_base": self.ws_base,
			"ws_okx_base": self.ws_okx_base,
			"rest_bases": self.rest_bases,
			"rest_provider": self.rest_provider,
			"rest_poll_sec": self.rest_poll_sec,
			"enable_rest_poll": self.enable_rest_poll,
			"enable_mock_price": self.enable_mock_price,
			"strat_sma_short": self.strat_sma_short,
			"strat_sma_long": self.strat_sma_long,
			"risk_max_position": self.risk_max_position,
			"risk_min_signal_interval_sec": self.risk_min_signal_interval_sec,
			"stop_loss_pct": self.stop_loss_pct,
			"take_profit_pct": self.take_profit_pct,
			"order_dry_run": self.order_dry_run,
			"has_api_key": bool(self.api_key and self.api_secret),
			"log_dir": self.log_dir,
			"log_level": self.log_level,
		}
