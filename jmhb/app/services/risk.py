"""风控中心

基于策略信号与行情实时检查：
- 限制最大持仓；
- 触发止损/止盈（对多空分别计算阈值）。
合规的订单请求通过事件总线发送到路由器。
"""

import asyncio
import time
from typing import Optional

from .event_bus import EventBus, SignalEvent, OrderRequest
from .portfolio import Portfolio
from .metrics import ORDERS_SENT


class RiskEngine:
	"""风控引擎，独立消费信号与 Tick 两类流"""
	def __init__(self, symbol: str, bus: EventBus, portfolio: Portfolio, logger, max_position: float, stop_loss_pct: float = 0.0, take_profit_pct: float = 0.0) -> None:
		self._symbol = symbol
		self._bus = bus
		self._portfolio = portfolio
		self._logger = logger
		self._max_position = max(0.0, max_position)
		self._stop_loss_pct = max(0.0, stop_loss_pct)
		self._take_profit_pct = max(0.0, take_profit_pct)
		self._task_signals: Optional[asyncio.Task] = None
		self._task_ticks: Optional[asyncio.Task] = None

	def update_max_position(self, max_position: float) -> None:
		# 热更新最大持仓
		self._max_position = max(0.0, max_position)
		self._logger.info(f"Risk param updated: max_position={self._max_position}")

	def update_sl_tp(self, stop_loss_pct: float, take_profit_pct: float) -> None:
		# 热更新止损/止盈百分比
		self._stop_loss_pct = max(0.0, stop_loss_pct)
		self._take_profit_pct = max(0.0, take_profit_pct)
		self._logger.info(f"Risk params updated: SL={self._stop_loss_pct}, TP={self._take_profit_pct}")

	async def _run_signals(self) -> None:
		# 信号风控：按最大仓位生成下单请求
		async for signal in self._bus.subscribe_signals():
			if signal.symbol != self._symbol:
				continue
			pos_qty = self._portfolio.position.quantity
			if signal.side == "buy":
				if pos_qty >= self._max_position - 1e-12:
					self._logger.debug("Risk blocked buy: position at/above max")
					continue
				qty = min(self._max_position - max(0.0, pos_qty), self._max_position)
			else:
				if pos_qty <= -self._max_position + 1e-12:
					self._logger.debug("Risk blocked sell: position at/below -max")
					continue
				qty = min(self._max_position - max(0.0, -pos_qty), self._max_position)
			order = OrderRequest(symbol=self._symbol, side=signal.side, quantity=round(qty, 8), ts_ms=signal.ts_ms)
			ORDERS_SENT.labels(side=order.side).inc()
			await self._bus.publish_order(order)
			self._logger.info(f"OrderRequest: {order.side} qty={order.quantity}")

	async def _run_ticks(self) -> None:
		# 持仓风控：根据最新价监控 SL/TP 触发
		async for tick in self._bus.subscribe_ticks():
			if tick.symbol != self._symbol:
				continue
			pos = self._portfolio.position
			qty = pos.quantity
			if abs(qty) < 1e-12:
				continue
			entry = pos.avg_price
			price = tick.price
			# 多头止损/止盈
			if qty > 0:
				sl = entry * (1 - self._stop_loss_pct) if self._stop_loss_pct > 0 else None
				tp = entry * (1 + self._take_profit_pct) if self._take_profit_pct > 0 else None
				if sl is not None and price <= sl:
					order = OrderRequest(symbol=self._symbol, side="sell", quantity=round(qty, 8), ts_ms=tick.ts_ms)
					ORDERS_SENT.labels(side=order.side).inc()
					await self._bus.publish_order(order)
					self._logger.info(f"StopLoss triggered: sell {order.quantity} @ {price}")
					continue
				if tp is not None and price >= tp:
					order = OrderRequest(symbol=self._symbol, side="sell", quantity=round(qty, 8), ts_ms=tick.ts_ms)
					ORDERS_SENT.labels(side=order.side).inc()
					await self._bus.publish_order(order)
					self._logger.info(f"TakeProfit triggered: sell {order.quantity} @ {price}")
			# 空头止损/止盈
			elif qty < 0:
				sl = entry * (1 + self._stop_loss_pct) if self._stop_loss_pct > 0 else None
				tp = entry * (1 - self._take_profit_pct) if self._take_profit_pct > 0 else None
				if sl is not None and price >= sl:
					order = OrderRequest(symbol=self._symbol, side="buy", quantity=round(abs(qty), 8), ts_ms=tick.ts_ms)
					ORDERS_SENT.labels(side=order.side).inc()
					await self._bus.publish_order(order)
					self._logger.info(f"StopLoss triggered: buy {order.quantity} @ {price}")
					continue
				if tp is not None and price <= tp:
					order = OrderRequest(symbol=self._symbol, side="buy", quantity=round(abs(qty), 8), ts_ms=tick.ts_ms)
					ORDERS_SENT.labels(side=order.side).inc()
					await self._bus.publish_order(order)
					self._logger.info(f"TakeProfit triggered: buy {order.quantity} @ {price}")

	async def start(self) -> None:
		# 并行启动两个消费循环
		if self._task_signals is None or self._task_signals.done():
			self._task_signals = asyncio.create_task(self._run_signals(), name="risk-engine-signals")
		if self._task_ticks is None or self._task_ticks.done():
			self._task_ticks = asyncio.create_task(self._run_ticks(), name="risk-engine-ticks")

	async def stop(self) -> None:
		if self._task_signals:
			self._task_signals.cancel()
		if self._task_ticks:
			self._task_ticks.cancel()
