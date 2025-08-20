"""行情订阅器（WebSocket）

支持 Binance 两种流式地址格式：
- /ws/<stream>
- /stream?streams=<stream>
自动重连与指数退避，推送到 EventBus。
"""

import asyncio
import json
import time
from typing import Optional

import websockets
import contextlib

from .event_bus import EventBus, MarketTick


class MarketDataSubscriber:
	"""基于 WebSocket 的行情订阅（trade 流）"""
	def __init__(self, symbol: str, bus: EventBus, logger, ws_base: str) -> None:
		self._symbol = symbol
		self._bus = bus
		self._logger = logger
		self._ws_base = ws_base.rstrip("/")
		self._task: Optional[asyncio.Task] = None
		self._stopping = asyncio.Event()

	def _stream_url(self) -> str:
		"""拼接流地址，若以 /stream 结尾则使用 combined stream。"""
		stream = f"{self._symbol.lower()}@trade"
		base = self._ws_base
		if base.endswith("/stream"):
			return f"{base}?streams={stream}"
		return f"{base}/{stream}"

	async def _run_forever(self) -> None:
		# 指数退避重连
		backoff = 1
		while not self._stopping.is_set():
			try:
				url = self._stream_url()
				self._logger.info(f"Connecting market data: {url}")
				async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
					backoff = 1
					async for raw in ws:
						if self._stopping.is_set():
							break
						try:
							msg = json.loads(raw)
							# combined stream 包一层 {stream, data}
							data = msg.get("data", msg)
							price = float(data.get("p") or data.get("c"))
							ts_ms = int(data.get("T") or time.time() * 1000)
							await self._bus.publish_tick(MarketTick(symbol=self._symbol, price=price, ts_ms=ts_ms))
						except Exception as e:
							# 单条解析异常不终止连接
							self._logger.exception(f"Failed to parse tick: {e}")
			except Exception as e:
				# 连接失败，按退避时间重试
				self._logger.warning(f"Market data connection error: {e}; retry in {backoff}s")
				await asyncio.sleep(backoff)
				backoff = min(backoff * 2, 30)

	async def start(self) -> None:
		"""启动订阅任务"""
		if self._task is None or self._task.done():
			self._stopping.clear()
			self._task = asyncio.create_task(self._run_forever(), name="market-data")

	async def stop(self) -> None:
		"""停止订阅任务"""
		self._stopping.set()
		if self._task:
			self._task.cancel()
			with contextlib.suppress(Exception):
				await self._task
