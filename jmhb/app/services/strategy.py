"""策略引擎：简单均线金叉/死叉

使用短/长周期 SMA 产生买卖信号，支持最小信号间隔，发往事件总线。
同时记录 Prometheus 指标与 UI 状态。
"""

import asyncio
import time
from collections import deque
from typing import Deque, Optional

from .event_bus import EventBus, MarketTick, SignalEvent
from .metrics import SIGNALS_EMITTED, SIGNAL_LATENCY_MS
from .state import StateTracker


class SmaStrategy:
	"""SMA 交叉策略"""
	def __init__(self, symbol: str, bus: EventBus, logger, short_window: int, long_window: int, min_interval_sec: int, state: Optional[StateTracker] = None) -> None:
		self._symbol = symbol
		self._bus = bus
		self._logger = logger
		self._short_window = max(1, short_window)
		self._long_window = max(self._short_window + 1, long_window)
		self._window_short: Deque[float] = deque(maxlen=self._short_window)
		self._window_long: Deque[float] = deque(maxlen=self._long_window)
		self._last_cross: Optional[str] = None  # "bull" or "bear"
		self._last_signal_ts_ms: int = 0
		self._min_interval_ms = int(min_interval_sec * 1000)
		self._task: Optional[asyncio.Task] = None
		self._state = state

	def update_params(self, short_window: int, long_window: int, min_interval_sec: int) -> None:
		"""热更新参数：调整窗口与最小间隔"""
		self._short_window = max(1, short_window)
		self._long_window = max(self._short_window + 1, long_window)
		self._window_short = deque(self._window_short, maxlen=self._short_window)
		self._window_long = deque(self._window_long, maxlen=self._long_window)
		self._min_interval_ms = int(min_interval_sec * 1000)
		self._logger.info(
			f"Strategy params updated: short={self._short_window}, long={self._long_window}, min_interval_ms={self._min_interval_ms}"
		)

	def _sma(self, window: Deque[float]) -> Optional[float]:
		# 计算简单移动平均
		if len(window) == 0:
			return None
		return sum(window) / len(window)

	async def _run(self) -> None:
		# 订阅 Tick 并驱动策略
		async for tick in self._bus.subscribe_ticks():
			if tick.symbol != self._symbol:
				continue
			self._window_short.append(tick.price)
			self._window_long.append(tick.price)
			if len(self._window_long) < self._long_window:
				continue
			short = self._sma(self._window_short)
			long = self._sma(self._window_long)
			if short is None or long is None:
				continue
			cross: Optional[str] = None
			if short > long and self._last_cross != "bull":
				cross = "bull"
			elif short < long and self._last_cross != "bear":
				cross = "bear"
			if cross:
				now_ms = tick.ts_ms
				if now_ms - self._last_signal_ts_ms < self._min_interval_ms:
					# 频率限制，避免抖动
					continue
				self._last_signal_ts_ms = now_ms
				self._last_cross = cross
				side = "buy" if cross == "bull" else "sell"
				SIGNALS_EMITTED.labels(side=side).inc()
				SIGNAL_LATENCY_MS.observe(max(0, (time.time() * 1000) - tick.ts_ms))
				signal = SignalEvent(symbol=self._symbol, side=side, reason=f"sma_cross_{cross}", ts_ms=now_ms)
				if self._state:
					self._state.set_signal(signal)
				await self._bus.publish_signal(signal)
				self._logger.info(f"Signal: {side} at price={tick.price} (short={short:.4f}, long={long:.4f})")

	async def start(self) -> None:
		"""启动策略任务"""
		if self._task is None or self._task.done():
			self._task = asyncio.create_task(self._run(), name="strategy-sma")

	async def stop(self) -> None:
		"""停止策略任务"""
		if self._task:
			self._task.cancel()
