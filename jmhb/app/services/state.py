"""UI 状态跟踪器

缓存最近的一条 Tick、策略信号与执行回报，供 Web 控制台展示。
"""

from dataclasses import dataclass, asdict
from typing import Optional

from .event_bus import MarketTick, SignalEvent, ExecutionReport


@dataclass
class UiState:
	# 最近一次行情/信号/回报
	last_tick: Optional[MarketTick] = None
	last_signal: Optional[SignalEvent] = None
	last_exec: Optional[ExecutionReport] = None

	def to_dict(self) -> dict:
		return {
			"last_tick": asdict(self.last_tick) if self.last_tick else None,
			"last_signal": asdict(self.last_signal) if self.last_signal else None,
			"last_exec": asdict(self.last_exec) if self.last_exec else None,
		}


class StateTracker:
	"""简单的内存态快照"""
	def __init__(self) -> None:
		self._state = UiState()

	def set_tick(self, t: MarketTick) -> None:
		self._state.last_tick = t

	def set_signal(self, s: SignalEvent) -> None:
		self._state.last_signal = s

	def set_exec(self, e: ExecutionReport) -> None:
		self._state.last_exec = e

	def snapshot(self) -> dict:
		# 以 dict 形式输出，方便 API 序列化
		return self._state.to_dict()
