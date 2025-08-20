"""行情 Tap

从总线订阅 Tick，更新投资组合最新价，累加指标，并可写入 UI 状态。
"""

import asyncio
from typing import Optional

from .event_bus import EventBus
from .metrics import TICKS_RECEIVED
from .portfolio import Portfolio
from .state import StateTracker


class MarketDataTap:
	"""轻量消费者：只做标记价更新与指标记录"""
	def __init__(self, bus: EventBus, portfolio: Portfolio, logger, state: Optional[StateTracker] = None) -> None:
		self._bus = bus
		self._portfolio = portfolio
		self._logger = logger
		self._task: Optional[asyncio.Task] = None
		self._state = state

	async def _run(self) -> None:
		async for tick in self._bus.subscribe_ticks():
			self._portfolio.update_mark(tick.price)
			TICKS_RECEIVED.inc()
			if self._state:
				self._state.set_tick(tick)

	async def start(self) -> None:
		"""启动消费者任务"""
		if self._task is None or self._task.done():
			self._task = asyncio.create_task(self._run(), name="market-tap")

	async def stop(self) -> None:
		"""停止消费者任务"""
		if self._task:
			self._task.cancel()
