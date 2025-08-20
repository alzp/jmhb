"""订单路由器

将风控后的下单请求路由到：
- 模拟撮合（dry-run）：立即按最新价成交；
- 真实交易所（CCXT）：发起市价单（示例仅演示，不含完整异常处理）。
并回写执行回报与 UI 状态。
"""

import asyncio
import time
import uuid
from typing import Optional

try:
	import ccxt  # type: ignore
except Exception:  # pragma: no cover
	ccxt = None

from .event_bus import EventBus, OrderRequest, ExecutionReport
from .portfolio import Portfolio
from .metrics import EXECUTIONS
from .state import StateTracker


class OrderRouter:
	"""订单路由与成交归档"""
	def __init__(self, exchange: str, symbol: str, bus: EventBus, portfolio: Portfolio, logger, dry_run: bool, api_key: str = "", api_secret: str = "", state: Optional[StateTracker] = None) -> None:
		self._exchange_name = exchange
		self._symbol = symbol
		self._bus = bus
		self._portfolio = portfolio
		self._logger = logger
		self._dry_run = dry_run
		self._api_key = api_key
		self._api_secret = api_secret
		self._task: Optional[asyncio.Task] = None
		self._ccxt = None
		self._state = state
		if not dry_run and ccxt is not None:
			klass = getattr(ccxt, exchange) if hasattr(ccxt, exchange) else None
			if klass is not None:
				self._ccxt = klass({
					"apiKey": api_key,
					"secret": api_secret,
					"enableRateLimit": True,
				})

	async def _handle_order(self, order: OrderRequest) -> None:
		order_id = uuid.uuid4().hex[:12]
		if self._dry_run or self._ccxt is None:
			# 模拟成交：直接更新持仓并回执
			self._portfolio.apply_fill(order.side, order.quantity, price=max(0.0, self._portfolio.last_price))
			report = ExecutionReport(
				order_id=order_id,
				symbol=order.symbol,
				side=order.side,
				quantity=order.quantity,
				success=True,
				message="dry_run_filled",
				ts_ms=int(time.time() * 1000),
			)
			await self._bus.publish_execution(report)
			if self._state:
				self._state.set_exec(report)
			EXECUTIONS.labels(result="ok").inc()
			self._logger.info(f"Dry-run filled: {order.side} {order.quantity}")
			return

		# 真实交易路径（示例）
		try:
			market_symbol = self._symbol.replace("USDT", "/USDT") if "/" not in self._symbol else self._symbol
			side = "buy" if order.side == "buy" else "sell"
			amount = order.quantity
			res = await asyncio.get_event_loop().run_in_executor(None, lambda: self._ccxt.create_order(market_symbol, "market", side, amount))
			self._portfolio.apply_fill(order.side, order.quantity, price=max(0.0, self._portfolio.last_price))
			report = ExecutionReport(
				order_id=str(res.get("id", order_id)),
				symbol=order.symbol,
				side=order.side,
				quantity=order.quantity,
				success=True,
				message="exchange_ack",
				ts_ms=int(time.time() * 1000),
			)
			await self._bus.publish_execution(report)
			if self._state:
				self._state.set_exec(report)
			EXECUTIONS.labels(result="ok").inc()
		except Exception as e:
			report = ExecutionReport(
				order_id=order_id,
				symbol=order.symbol,
				side=order.side,
				quantity=order.quantity,
				success=False,
				message=f"exchange_error: {e}",
				ts_ms=int(time.time() * 1000),
			)
			await self._bus.publish_execution(report)
			if self._state:
				self._state.set_exec(report)
			EXECUTIONS.labels(result="error").inc()
			self._logger.warning(f"Order failed: {e}")

	async def _run(self) -> None:
		# 消费下单请求并处理
		async for order in self._bus.subscribe_orders():
			await self._handle_order(order)

	async def start(self) -> None:
		if self._task is None or self._task.done():
			self._task = asyncio.create_task(self._run(), name="order-router")

	async def stop(self) -> None:
		if self._task:
			self._task.cancel()
