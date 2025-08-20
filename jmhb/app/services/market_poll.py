"""行情 REST 轮询兜底

在 WS 不可用时，轮询多个 REST 域名的 /api/v3/ticker/price，
或使用 Coingecko 简单价格接口；也可启用本地 mock 价格生成。
"""

import asyncio
import math
import random
import time
from typing import Optional, List

import aiohttp

from .event_bus import EventBus, MarketTick


# 常见交易对到 Coingecko id 的映射（仅用于兜底，不保证齐全）
COINGECKO_IDS = {
	"BTCUSDT": ("bitcoin", "usd"),
	"ETHUSDT": ("ethereum", "usd"),
	"SOLUSDT": ("solana", "usd"),
	"DOGEUSDT": ("dogecoin", "usd"),
	"BNBUSDT": ("binancecoin", "usd"),
}


class RestTickerPoller:
	"""REST 轮询器：支持 binance/coingecko/provider 选择与 mock"""
	def __init__(self, symbol: str, rest_bases: List[str], poll_sec: int, bus: EventBus, logger, provider: str = "binance", enable_mock: bool = False) -> None:
		self._symbol = symbol
		self._rest_bases = [b.rstrip('/') for b in rest_bases]
		self._poll_sec = max(1, poll_sec)
		self._bus = bus
		self._logger = logger
		self._task: Optional[asyncio.Task] = None
		self._provider = provider
		self._enable_mock = enable_mock
		self._mock_t = 0

	def _coingecko_endpoint(self) -> Optional[str]:
		pair = COINGECKO_IDS.get(self._symbol.upper())
		if not pair:
			return None
		coin_id, vs = pair
		return f"https://api.coingecko.com/api/v3/simple/price?ids={coin_id}&vs_currencies={vs}"

	def _binance_endpoints(self) -> List[str]:
		return [f"{b}/api/v3/ticker/price?symbol={self._symbol.upper()}" for b in self._rest_bases]

	def _symbol_price_from_coingecko(self, data: dict) -> float:
		pair = COINGECKO_IDS.get(self._symbol.upper())
		if not pair:
			raise RuntimeError("coingecko id not mapped for symbol")
		coin_id, vs = pair
		return float(data.get(coin_id, {}).get(vs))

	def _gen_mock_price(self) -> float:
		# 简单的平滑振荡 + 随机扰动
		base = 60000.0
		amp = 300.0
		self._mock_t += self._poll_sec
		noise = random.uniform(-50, 50)
		return base + amp * math.sin(self._mock_t / 15.0) + noise

	async def _run(self) -> None:
		if self._enable_mock:
			# 本地 mock 价格
			while True:
				price = self._gen_mock_price()
				ts_ms = int(time.time() * 1000)
				await self._bus.publish_tick(MarketTick(symbol=self._symbol, price=price, ts_ms=ts_ms))
				await asyncio.sleep(self._poll_sec)

		if self._provider == "coingecko":
			endpoint = self._coingecko_endpoint()
			if not endpoint:
				self._logger.warning(f"No coingecko mapping for symbol {self._symbol}; skip coingecko provider")
			else:
				async with aiohttp.ClientSession() as session:
					while True:
						try:
							async with session.get(endpoint, timeout=10) as resp:
								if resp.status != 200:
									raise RuntimeError(f"HTTP {resp.status}")
								data = await resp.json()
								price = self._symbol_price_from_coingecko(data)
								ts_ms = int(time.time() * 1000)
								await self._bus.publish_tick(MarketTick(symbol=self._symbol, price=price, ts_ms=ts_ms))
						except Exception as e:
							self._logger.warning(f"REST poll (coingecko) error: {e}")
						await asyncio.sleep(self._poll_sec)
				return

		# binance provider: 轮询多个域名
		endpoints = self._binance_endpoints()
		idx = 0
		async with aiohttp.ClientSession() as session:
			while True:
				endpoint = endpoints[idx % len(endpoints)]
				idx += 1
				try:
					async with session.get(endpoint, timeout=10) as resp:
						if resp.status != 200:
							raise RuntimeError(f"HTTP {resp.status}")
						data = await resp.json()
						price = float(data.get('price'))
						ts_ms = int(time.time() * 1000)
						await self._bus.publish_tick(MarketTick(symbol=self._symbol, price=price, ts_ms=ts_ms))
				except Exception as e:
					# 记录失败域名与错误，下一轮换下一个域名
					self._logger.warning(f"REST poll error from {endpoint}: {e}")
				await asyncio.sleep(self._poll_sec)

	async def start(self) -> None:
		"""启动轮询任务"""
		if self._task is None or self._task.done():
			self._task = asyncio.create_task(self._run(), name="rest-poller")

	async def stop(self) -> None:
		"""停止轮询任务"""
		if self._task:
			self._task.cancel()
