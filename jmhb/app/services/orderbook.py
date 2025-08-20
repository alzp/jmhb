"""撮合深度（合成版）

在无法订阅真实深度时，基于最新价合成 N 档买/卖盘，仅用于前端展示。
"""

import math
import random
from typing import List, Tuple

from .portfolio import Portfolio


class SyntheticOrderBook:
	def __init__(self, portfolio: Portfolio) -> None:
		self._pf = portfolio

	def get_book(self, levels: int = 15) -> dict:
		price = max(1e-9, self._pf.last_price or 30000.0)
		spread = max(price * 0.0002, 0.5)
		bids: List[Tuple[float, float]] = []
		asks: List[Tuple[float, float]] = []
		for i in range(levels):
			p_bid = price - spread * (i + 1)
			p_ask = price + spread * (i + 1)
			q_bid = round(0.001 + random.random() * 0.01, 6)
			q_ask = round(0.001 + random.random() * 0.01, 6)
			bids.append([round(p_bid, 2), q_bid])
			asks.append([round(p_ask, 2), q_ask])
		return {"bids": bids, "asks": asks, "mid": price}
