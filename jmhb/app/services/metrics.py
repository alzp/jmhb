"""Prometheus 指标定义与导出工具"""

from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

# 计数器
TICKS_RECEIVED = Counter("ticks_received_total", "接收的行情 Tick 数量")
SIGNALS_EMITTED = Counter("signals_emitted_total", "发出的交易信号数量", ["side"])
ORDERS_SENT = Counter("orders_sent_total", "发出的下单请求数量", ["side"])
EXECUTIONS = Counter("executions_total", "执行回报数量", ["result"])  # result in {ok, error}

# 直方图（延迟分布）
SIGNAL_LATENCY_MS = Histogram("signal_latency_ms", "从行情到信号的延迟(毫秒)", buckets=(1, 5, 10, 20, 50, 100, 250, 500, 1000, 2000))


def metrics_endpoint_body() -> tuple[bytes, str]:
	"""返回指标页面的响应体与 Content-Type"""
	return generate_latest(), CONTENT_TYPE_LATEST
