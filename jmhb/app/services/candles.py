"""K 线聚合器（基于 Tick 合成 OHLC）

按固定周期（秒）将 Tick 聚合为蜡烛：open/high/low/close/volume。
仅内存维护最近若干根，供 API 与前端展示。
"""

import asyncio
from collections import deque
from dataclasses import dataclass
from typing import Deque, Dict, List, Optional

from .event_bus import EventBus, MarketTick


@dataclass
class Candle:
	"""单根 K 线"""
	start_ms: int
	open: float
	high: float
	low: float
	close: float
	volume: int

	def to_list(self) -> list:
		# 供图表库使用的 [open, close, low, high]
		return [self.open, self.close, self.low, self.high]


class CandleAggregator:
	"""Tick -> Candles 聚合服务"""
	def __init__(self, symbol: str, bus: EventBus, logger, max_len: int = 1000) -> None:
		self._symbol = symbol
		self._bus = bus
		self._logger = logger
		self._max_len = max_len
		self._by_interval: Dict[int, Deque[Candle]] = {}
		self._task: Optional[asyncio.Task] = None
		self._intervals_tracked: set[int] = set()

	def ensure_interval(self, interval_sec: int) -> None:
		if interval_sec not in self._by_interval:
			self._by_interval[interval_sec] = deque(maxlen=self._max_len)
			self._intervals_tracked.add(interval_sec)

	def _apply_tick(self, interval_sec: int, tick: MarketTick) -> None:
		bucket_ms = (tick.ts_ms // (interval_sec * 1000)) * (interval_sec * 1000)
		candles = self._by_interval[interval_sec]
		if candles and candles[-1].start_ms == bucket_ms:
			c = candles[-1]
			c.high = max(c.high, tick.price)
			c.low = min(c.low, tick.price)
			c.close = tick.price
			c.volume += 1
		else:
			# 新开一根 K 线（上一根自动保留在 deque 中）
			candles.append(Candle(start_ms=bucket_ms, open=tick.price, high=tick.price, low=tick.price, close=tick.price, volume=1))

	async def _run(self) -> None:
		async for tick in self._bus.subscribe_ticks():
			if tick.symbol != self._symbol:
				continue
			for interval in list(self._intervals_tracked):
				self._apply_tick(interval, tick)

	def get_candles(self, interval_sec: int, limit: int) -> list:
		self.ensure_interval(interval_sec)
		candles = self._by_interval[interval_sec]
		res = list(candles)[-limit:]
		# 输出按时间升序
		items = []
		for c in res:
			items.append({
				"t": c.start_ms,
				"ts": c.start_ms // 1000,
				"o": c.open,
				"h": c.high,
				"l": c.low,
				"c": c.close,
				"v": c.volume,
			})
		return items

	async def start(self) -> None:
		if self._task is None or self._task.done():
			# 默认跟踪 60s K
			self.ensure_interval(60)
			self._task = asyncio.create_task(self._run(), name="candle-aggregator")

	async def stop(self) -> None:
		if self._task:
			self._task.cancel()
