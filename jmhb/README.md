### 自动加密货币交易系统（最小可运行骨架）

- 运行环境: Python 3.10+
- Web 管理: FastAPI (内置 Swagger UI)
- 行情: Binance WebSocket（BTCUSDT 逐笔成交）
- 策略: 简单 SMA 金叉/死叉
- 风控: 最大仓位与最小间隔
- 下单: Dry-run（未提供交易所 Key 时仅模拟）

#### 快速启动

1. 创建虚拟环境并安装依赖
```bash
python -m venv .venv
. .venv/Scripts/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. 拷贝环境变量模板并按需修改
```bash
copy .env.example .env  # Windows
```

3. 启动服务
```bash
uvicorn app.main:app --reload --port 8000
```

4. 打开接口文档
- 浏览器访问: `http://127.0.0.1:8000/docs`

#### 环境变量
- `EXCHANGE` 交易所标识，默认 `binance`
- `SYMBOL` 订阅交易对，默认 `BTCUSDT`
- `STRAT_SMA_SHORT` 短均线窗口，默认 `10`
- `STRAT_SMA_LONG` 长均线窗口，默认 `30`
- `RISK_MAX_POSITION` 最大仓位（张/币），默认 `0.01`
- `RISK_MIN_SIGNAL_INTERVAL_SEC` 信号最小间隔（秒），默认 `2`
- `ORDER_DRY_RUN` 是否模拟下单，默认 `true`
- `API_KEY`/`API_SECRET` 交易所 API（可选）

#### 主要模块
- `app/services/market_data.py` 行情订阅
- `app/services/strategy.py` 策略引擎
- `app/services/risk.py` 风控中心
- `app/services/order_router.py` 订单路由
- `app/services/portfolio.py` 资产与仓位
- `app/services/event_bus.py` 进程内事件总线
- `app/services/logging_setup.py` 日志

此骨架可直接运行，实际交易前需完善风控、签名、持久化与监控。
