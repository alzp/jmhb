"""OKX 行情订阅器（WebSocket v5 public trades）"""

import asyncio
import json
from typing import Optional

import websockets
import contextlib

from .event_bus import EventBus, MarketTick


def _to_okx_inst_id(symbol: str) -> str:
	# BTCUSDT -> BTC-USDT
	if '-' in symbol:
		return symbol
	base = symbol[:-4]
	quote = symbol[-4:]
	return f"{base}-{quote}"


class OkxMarketDataSubscriber:
	def __init__(self, symbol: str, bus: EventBus, logger, ws_base: str = "wss://ws.okx.com:8443/ws/v5/public") -> None:
		self._symbol = symbol
		self._inst_id = _to_okx_inst_id(symbol.upper())
		self._bus = bus
		self._logger = logger
		self._ws_base = ws_base.rstrip("/")
		self._task: Optional[asyncio.Task] = None
		self._stopping = asyncio.Event()

	async def _run_forever(self) -> None:
		backoff = 1
		sub_msg = json.dumps({
			"op": "subscribe",
			"args": [{"channel": "trades", "instId": self._inst_id}],
		})
		url = self._ws_base
		while not self._stopping.is_set():
			try:
				self._logger.info(f"Connecting OKX market data: {url} {self._inst_id}")
				async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
					await ws.send(sub_msg)
					backoff = 1
					async for raw in ws:
						if self._stopping.is_set():
							break
						try:
							msg = json.loads(raw)
							# OKX trades push: {arg:{}, data:[{px, ts, ...}]}
							data = msg.get("data")
							if not data:
								continue
							for item in data:
								price = float(item["px"]) if isinstance(item, dict) else float(item.get("px"))
								ts_ms = int(item["ts"]) if isinstance(item, dict) else int(item.get("ts"))
								await self._bus.publish_tick(MarketTick(symbol=self._symbol, price=price, ts_ms=ts_ms))
						except Exception as e:
							self._logger.exception(f"OKX parse error: {e}")
			except Exception as e:
				self._logger.warning(f"OKX market data error: {e}; retry in {backoff}s")
				await asyncio.sleep(backoff)
				backoff = min(backoff * 2, 30)

	async def start(self) -> None:
		if self._task is None or self._task.done():
			self._stopping.clear()
			self._task = asyncio.create_task(self._run_forever(), name="okx-market-data")

	async def stop(self) -> None:
		self._stopping.set()
		if self._task:
			self._task.cancel()
			with contextlib.suppress(Exception):
				await self._task
