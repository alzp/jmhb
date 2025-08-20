"""信号存储

订阅策略信号并在内存保存最近 N 条，供前端叠加在 K 线上显示。
"""

import asyncio
from collections import deque
from dataclasses import dataclass
from typing import Deque, List, Optional

from .event_bus import EventBus, SignalEvent


@dataclass
class SignalRecord:
	symbol: str
	ts_ms: int
	side: str  # "buy" | "sell"
	reason: str


class SignalStore:
	def __init__(self, bus: EventBus, logger, max_len: int = 2000) -> None:
		self._bus = bus
		self._logger = logger
		self._max_len = max_len
		self._items: Deque[SignalRecord] = deque(maxlen=max_len)
		self._task: Optional[asyncio.Task] = None

	def list_last(self, limit: int = 200, symbol: Optional[str] = None) -> List[dict]:
		items = list(self._items)
		if symbol:
			items = [s for s in items if s.symbol.upper() == symbol.upper()]
		items = items[-limit:]
		return [{"symbol": s.symbol, "ts_ms": s.ts_ms, "side": s.side, "reason": s.reason} for s in items]

	async def _run(self) -> None:
		async for sig in self._bus.subscribe_signals():
			self._items.append(SignalRecord(symbol=sig.symbol, ts_ms=sig.ts_ms, side=sig.side, reason=sig.reason))

	async def start(self) -> None:
		if self._task is None or self._task.done():
			self._task = asyncio.create_task(self._run(), name="signal-store")

	async def stop(self) -> None:
		if self._task:
			self._task.cancel()
