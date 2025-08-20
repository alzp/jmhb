"""应用入口（FastAPI）

组装各服务组件，提供健康检查、状态查询、参数热更新、监控指标与 Web 控制台页面。
"""

import asyncio
import contextlib
from fastapi import FastAPI, Response, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi import Request
from pydantic import BaseModel

from .core.config import Settings
from .services.logging_setup import setup_logging
from .services.event_bus import EventBus
from .services.portfolio import Portfolio
from .services.market_data import MarketDataSubscriber
from .services.market_data_okx import OkxMarketDataSubscriber
from .services.market_tap import MarketDataTap
from .services.market_poll import RestTickerPoller
from .services.strategy import SmaStrategy
from .services.risk import RiskEngine
from .services.order_router import OrderRouter
from .services.metrics import metrics_endpoint_body, EXECUTIONS
from .services.state import StateTracker
from .services.candles import CandleAggregator
from .services.signal_store import SignalStore
from .services.orderbook import SyntheticOrderBook


settings = Settings()
logger = setup_logging(settings.log_dir, settings.log_level)

# 依赖注入：总线、账户、UI 状态
bus = EventBus()
portfolio = Portfolio(symbol=settings.symbol)
state = StateTracker()

# 行情（WS + REST 兜底）
if settings.market_source.lower() == "okx":
	market_data = OkxMarketDataSubscriber(symbol=settings.symbol, bus=bus, logger=logger, ws_base=settings.ws_okx_base)
else:
	market_data = MarketDataSubscriber(symbol=settings.symbol, bus=bus, logger=logger, ws_base=settings.ws_base)

rest_poller = RestTickerPoller(
	symbol=settings.symbol,
	rest_bases=settings.rest_bases,
	poll_sec=settings.rest_poll_sec,
	bus=bus,
	logger=logger,
	provider=settings.rest_provider,
	enable_mock=settings.enable_mock_price,
)
market_tap = MarketDataTap(bus=bus, portfolio=portfolio, logger=logger, state=state)

# K 线与信号、深度
candles = CandleAggregator(symbol=settings.symbol, bus=bus, logger=logger)
signal_store = SignalStore(bus=bus, logger=logger)
orderbook = SyntheticOrderBook(portfolio=portfolio)

# 策略、风控、路由
strategy = SmaStrategy(
	symbol=settings.symbol,
	bus=bus,
	logger=logger,
	short_window=settings.strat_sma_short,
	long_window=settings.strat_sma_long,
	min_interval_sec=settings.risk_min_signal_interval_sec,
	state=state,
)
risk = RiskEngine(
	symbol=settings.symbol,
	bus=bus,
	portfolio=portfolio,
	logger=logger,
	max_position=settings.risk_max_position,
	stop_loss_pct=settings.stop_loss_pct,
	take_profit_pct=settings.take_profit_pct,
)
order_router = OrderRouter(
	exchange=settings.exchange,
	symbol=settings.symbol,
	bus=bus,
	portfolio=portfolio,
	logger=logger,
	dry_run=settings.order_dry_run,
	api_key=settings.api_key,
	api_secret=settings.api_secret,
	state=state,
)

# Web 资源
templates = Jinja2Templates(directory="app/templates")
app = FastAPI(title="Crypto Trading System", version="0.9.0")


async def _stop_all() -> None:
	with contextlib.suppress(Exception):
		await market_data.stop()
	if settings.enable_rest_poll:
		with contextlib.suppress(Exception):
			await rest_poller.stop()
	with contextlib.suppress(Exception):
		await market_tap.stop()
	with contextlib.suppress(Exception):
		await candles.stop()
	with contextlib.suppress(Exception):
		await signal_store.stop()
	with contextlib.suppress(Exception):
		await strategy.stop()
	with contextlib.suppress(Exception):
		await risk.stop()
	with contextlib.suppress(Exception):
		await order_router.stop()


async def _start_all() -> None:
	await market_data.start()
	if settings.enable_rest_poll:
		await rest_poller.start()
	await market_tap.start()
	await candles.start()
	await signal_store.start()
	await strategy.start()
	await risk.start()
	await order_router.start()


async def _switch_symbol(new_symbol: str) -> None:
	"""停止现有任务，重建并按新交易对启动"""
	global portfolio, market_data, market_tap, candles, strategy, risk, order_router, rest_poller
	await _stop_all()
	settings.symbol = new_symbol
	portfolio = Portfolio(symbol=settings.symbol)
	market_tap = MarketDataTap(bus=bus, portfolio=portfolio, logger=logger, state=state)
	candles = CandleAggregator(symbol=settings.symbol, bus=bus, logger=logger)
	if settings.market_source.lower() == "okx":
		market_data = OkxMarketDataSubscriber(symbol=settings.symbol, bus=bus, logger=logger, ws_base=settings.ws_okx_base)
	else:
		market_data = MarketDataSubscriber(symbol=settings.symbol, bus=bus, logger=logger, ws_base=settings.ws_base)
	rest_poller = RestTickerPoller(
		symbol=settings.symbol,
		rest_bases=settings.rest_bases,
		poll_sec=settings.rest_poll_sec,
		bus=bus,
		logger=logger,
		provider=settings.rest_provider,
		enable_mock=settings.enable_mock_price,
	)
	strategy = SmaStrategy(
		symbol=settings.symbol,
		bus=bus,
		logger=logger,
		short_window=settings.strat_sma_short,
		long_window=settings.strat_sma_long,
		min_interval_sec=settings.risk_min_signal_interval_sec,
		state=state,
	)
	risk = RiskEngine(
		symbol=settings.symbol,
		bus=bus,
		portfolio=portfolio,
		logger=logger,
		max_position=settings.risk_max_position,
		stop_loss_pct=settings.stop_loss_pct,
		take_profit_pct=settings.take_profit_pct,
	)
	order_router = OrderRouter(
		exchange=settings.exchange,
		symbol=settings.symbol,
		bus=bus,
		portfolio=portfolio,
		logger=logger,
		dry_run=settings.order_dry_run,
		api_key=settings.api_key,
		api_secret=settings.api_secret,
		state=state,
	)
	await _start_all()


@app.on_event("startup")
async def on_startup() -> None:
	"""启动各后台协程任务"""
	logger.info("Starting services...")
	await _start_all()
	logger.info("Services started")


@app.on_event("shutdown")
async def on_shutdown() -> None:
	"""优雅停止后台协程任务"""
	logger.info("Stopping services...")
	await _stop_all()
	logger.info("Services stopped")


class UpdateParams(BaseModel):
	"""参数热更新请求体"""
	strat_sma_short: int | None = None
	strat_sma_long: int | None = None
	risk_max_position: float | None = None
	min_signal_interval_sec: int | None = None
	stop_loss_pct: float | None = None
	take_profit_pct: float | None = None


class UpdateSymbol(BaseModel):
	symbol: str


@app.get("/")
async def index(request: Request) -> HTMLResponse:
	"""Web 控制台首页"""
	return templates.TemplateResponse(
		"index.html",
		{
			"request": request,
			"symbol": settings.symbol,
		}
	)


@app.get("/health")
async def health() -> dict:
	"""健康检查"""
	return {"ok": True}


@app.get("/status")
async def status() -> dict:
	"""系统状态：设置、持仓与 UI 快照 + 合成深度"""
	pos = portfolio.position
	return {
		"settings": settings.to_dict(),
		"position": {
			"symbol": pos.symbol,
			"quantity": pos.quantity,
			"avg_price": pos.avg_price,
			"last_price": portfolio.last_price,
			"unrealized_pnl": portfolio.unrealized_pnl(),
		},
		"orderbook": orderbook.get_book(15),
		"ui": state.snapshot(),
	}


@app.get("/candles")
async def get_candles(interval_sec: int = 60, limit: int = 200) -> dict:
	"""获取 K 线数据（默认 1 分钟，返回最近 200 根）"""
	return {"symbol": settings.symbol, "interval_sec": interval_sec, "items": candles.get_candles(interval_sec, limit)}


@app.get("/signals")
async def get_signals(limit: int = 200) -> dict:
	"""获取最近策略信号，供前端叠加到 K 线上"""
	return {"items": signal_store.list_last(limit, symbol=settings.symbol)}


@app.post("/symbol")
async def change_symbol(body: UpdateSymbol) -> dict:
	"""切换交易对（例如 BTCUSDT/ETHUSDT）并重启后台流"""
	try:
		sym = (body.symbol or "").strip().upper()
		if not sym:
			raise ValueError("symbol empty")
		await _switch_symbol(sym)
		return {"ok": True, "symbol": sym}
	except Exception as e:
		logger.warning(f"switch symbol failed: {e}")
		raise HTTPException(status_code=400, detail=str(e))


@app.post("/strategy/params")
async def update_params(body: UpdateParams) -> dict:
	"""热更新策略/风控参数"""
	if body.strat_sma_short is not None or body.strat_sma_long is not None or body.min_signal_interval_sec is not None:
		strategy.update_params(
			short_window=body.strat_sma_short or settings.strat_sma_short,
			long_window=body.strat_sma_long or settings.strat_sma_long,
			min_interval_sec=body.min_signal_interval_sec or settings.risk_min_signal_interval_sec,
		)
	if body.risk_max_position is not None:
		risk.update_max_position(body.risk_max_position)
	if body.stop_loss_pct is not None or body.take_profit_pct is not None:
		risk.update_sl_tp(
			stop_loss_pct=body.stop_loss_pct if body.stop_loss_pct is not None else settings.stop_loss_pct,
			take_profit_pct=body.take_profit_pct if body.take_profit_pct is not None else settings.take_profit_pct,
		)
	return {"ok": True}


@app.get("/metrics")
async def metrics() -> Response:
	"""Prometheus 指标导出端点"""
	body, content_type = metrics_endpoint_body()
	return Response(content=body, media_type=content_type)
