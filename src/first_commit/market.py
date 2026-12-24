from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from .models import ITEMS, WorldState
from .rng import SplitMix64


@dataclass
class Order:
    agent_id: str
    side: str
    item: str
    requested: int
    offered: int
    price: int
    filled: int = 0
    reason: str | None = None
    trade_ids: list[str] = field(default_factory=list)

    @property
    def left(self) -> int:
        return self.offered - self.filled


@dataclass(frozen=True)
class Trade:
    trade_id: str
    item: str
    seller: str
    buyer: str
    qty: int
    price: int


def build_orders(state: WorldState) -> list[Order]:
    orders = []
    for agent_id, agent in sorted(state.agents.items()):
        plan = agent.plan
        if plan is None or not plan.active(state.day):
            continue
        if plan.sell:
            free = max(0, agent.stock[plan.sell.item] - plan.sell.keep)
            wanted = plan.sell.qty_per_day
            orders.append(Order(agent_id, "sell", plan.sell.item, wanted, min(wanted, free), plan.sell.price))
        if plan.buy:
            wanted = plan.buy.qty_per_day
            orders.append(Order(agent_id, "buy", plan.buy.item, wanted, wanted, plan.buy.price))
    return orders


def _ranked(orders: Iterable[Order], rng: SplitMix64, descending: bool) -> list[Order]:
    canonical = sorted(orders, key=lambda o: o.agent_id)
    return sorted(rng.shuffled(canonical), key=lambda o: -o.price if descending else o.price)


def _buy_reason(buy: Order, sells: list[Order]) -> str | None:
    if not buy.left:
        return None
    others = [s for s in sells if s.left and s.agent_id != buy.agent_id]
    if not others:
        return "no_offer"
    return "insufficient_credits" if others[0].price <= buy.price else "price_above_bid"


def _sell_reason(sell: Order, buys: list[Order]) -> str | None:
    if sell.left:
        waiting = [b for b in buys if b.left and b.agent_id != sell.agent_id]
        return "price_above_bid" if any(b.price < sell.price for b in waiting) else "no_bid"
    return "stock_limited" if sell.offered < sell.requested else None


def match(orders: list[Order], credits: dict[str, int], market_seed: str, day: int) -> list[Trade]:
    rng = SplitMix64.from_hex(market_seed)
    wallet = dict(credits)
    trades: list[Trade] = []
    for item in ITEMS:
        sells = _ranked((o for o in orders if o.item == item and o.side == "sell"), rng, descending=False)
        buys = _ranked((o for o in orders if o.item == item and o.side == "buy"), rng, descending=True)
        for buy in buys:
            for sell in sells:
                if sell.price > buy.price:
                    break
                if sell.agent_id == buy.agent_id:
                    continue
                qty = min(buy.left, sell.left, wallet[buy.agent_id] // sell.price)
                if qty < 1:
                    continue
                trade = Trade(f"t{day:04d}-{len(trades) + 1:03d}", item, sell.agent_id, buy.agent_id, qty, sell.price)
                trades.append(trade)
                for order in (buy, sell):
                    order.filled += qty
                    order.trade_ids.append(trade.trade_id)
                wallet[buy.agent_id] -= qty * sell.price
                wallet[sell.agent_id] += qty * sell.price
            buy.reason = _buy_reason(buy, sells)
        for sell in sells:
            sell.reason = _sell_reason(sell, buys)
    return trades
