"""事件模型与进程内事件总线

包含行情 Tick、策略信号、下单请求与执行回报的轻量数据类，
并提供基于 asyncio.Queue 的发布/订阅接口，用于模块间解耦通信。
"""

import asyncio
from dataclasses import dataclass
from typing import AsyncIterator, Optional


@dataclass
class MarketTick:
	"""行情逐笔/价格快照

	- symbol: 交易对
	- price: 成交/最新价
	- ts_ms: 毫秒时间戳
	"""
	symbol: str
	price: float
	ts_ms: int


@dataclass
class SignalEvent:
	"""策略产生的买卖信号

	- side: "buy" 或 "sell"
	- reason: 触发原因（如均线金叉/死叉）
	- ts_ms: 毫秒时间戳
	"""
	symbol: str
	side: str  # "buy" or "sell"
	reason: str
	ts_ms: int


@dataclass
class OrderRequest:
	"""下单请求（路由到交易所或模拟撮合）"""
	symbol: str
	side: str  # "buy" or "sell"
	quantity: float
	ts_ms: int


@dataclass
class ExecutionReport:
	"""下单执行回报（成功/失败回执）"""
	order_id: str
	symbol: str
	side: str
	quantity: float
	success: bool
	message: str
	ts_ms: int


class EventBus:
	"""进程内事件总线，使用队列实现发布/订阅模式。"""
	def __init__(self) -> None:
		# 四类事件各自独立队列，避免相互阻塞
		self._ticks: asyncio.Queue[MarketTick] = asyncio.Queue(maxsize=10000)
		self._signals: asyncio.Queue[SignalEvent] = asyncio.Queue(maxsize=1000)
		self._orders: asyncio.Queue[OrderRequest] = asyncio.Queue(maxsize=1000)
		self._executions: asyncio.Queue[ExecutionReport] = asyncio.Queue(maxsize=1000)

	async def publish_tick(self, tick: MarketTick) -> None:
		# 发布行情
		await self._ticks.put(tick)

	async def publish_signal(self, signal: SignalEvent) -> None:
		# 发布策略信号
		await self._signals.put(signal)

	async def publish_order(self, order: OrderRequest) -> None:
		# 发布下单请求
		await self._orders.put(order)

	async def publish_execution(self, exec_report: ExecutionReport) -> None:
		# 发布执行回报
		await self._executions.put(exec_report)

	async def subscribe_ticks(self) -> AsyncIterator[MarketTick]:
		# 订阅行情流（无限循环读取队列）
		while True:
			item = await self._ticks.get()
			yield item

	async def subscribe_signals(self) -> AsyncIterator[SignalEvent]:
		# 订阅策略信号流
		while True:
			item = await self._signals.get()
			yield item

	async def subscribe_orders(self) -> AsyncIterator[OrderRequest]:
		# 订阅下单请求流
		while True:
			item = await self._orders.get()
			yield item

	async def subscribe_executions(self) -> AsyncIterator[ExecutionReport]:
		# 订阅执行回报流
		while True:
			item = await self._executions.get()
			yield item
