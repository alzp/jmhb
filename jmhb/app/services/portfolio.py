"""资产/仓位管理（内存实现）

维护单品种持仓的数量、均价、最新价，提供敞口与未实现盈亏计算。
"""

from dataclasses import dataclass
from typing import Tuple


@dataclass
class Position:
	"""持仓信息

	- quantity: 仓位数量（正=多，负=空）
	- avg_price: 开仓均价（方向加权）
	"""
	symbol: str
	quantity: float = 0.0  # positive = long, negative = short
	avg_price: float = 0.0


class Portfolio:
	"""投资组合（单品种演示）"""
	def __init__(self, symbol: str) -> None:
		self._symbol = symbol
		self._position = Position(symbol=symbol)
		self._last_price: float = 0.0

	@property
	def symbol(self) -> str:
		return self._symbol

	@property
	def position(self) -> Position:
		return self._position

	@property
	def last_price(self) -> float:
		return self._last_price

	def update_mark(self, price: float) -> None:
		# 更新最新价（行情推送）
		self._last_price = price

	def apply_fill(self, side: str, quantity: float, price: float) -> None:
		"""应用一笔成交到持仓（更新数量与均价）"""
		qty_signed = quantity if side == "buy" else -quantity
		new_qty = self._position.quantity + qty_signed
		if self._position.quantity == 0:
			# 首笔开仓，均价等于成交价
			self._position.avg_price = price
		elif (self._position.quantity > 0 and qty_signed > 0) or (self._position.quantity < 0 and qty_signed < 0):
			# 同向加仓，按权重更新均价
			total_cost = self._position.avg_price * abs(self._position.quantity) + price * abs(qty_signed)
			total_qty = abs(self._position.quantity) + abs(qty_signed)
			self._position.avg_price = total_cost / total_qty if total_qty > 0 else 0.0
		elif (self._position.quantity > 0 and qty_signed < 0) or (self._position.quantity < 0 and qty_signed > 0):
			# 减仓或反手
			if abs(qty_signed) >= abs(self._position.quantity):
				# 反手或平仓后反手，均价切换为当前价
				self._position.avg_price = price
			else:
				# 部分减仓，均价保持不变
				pass

		self._position.quantity = new_qty
		self._last_price = price if price > 0 else self._last_price

	def exposure(self) -> float:
		# 名义敞口（数量 * 最新价）
		return self._position.quantity * self._last_price

	def is_flat(self) -> bool:
		# 是否空仓
		return abs(self._position.quantity) < 1e-12

	def unrealized_pnl(self) -> float:
		# 未实现盈亏（按最新价与均价差计算）
		qty = self._position.quantity
		if abs(qty) < 1e-12:
			return 0.0
		return (self._last_price - self._position.avg_price) * qty
