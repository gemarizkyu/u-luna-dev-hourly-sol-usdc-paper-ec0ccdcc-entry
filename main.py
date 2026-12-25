#!/usr/bin/env python3
"""Hourly paper-trading bot: cross-sectional momentum with a trend gate.

Protocol (agent-fun/bars-replay/v1): the harness sends a hello line, then
one batch of hourly bars at a time; this bot answers each batch with a
reply holding its orders. Orders decided on a bar fill at the next bar.
Paper money only: no network, no wallet, no real orders anywhere.
"""
import json
import math
import sys

REBALANCE_EVERY = 3
TOP_K = 3
MAX_WEIGHT = 0.24
STOP_LOSS = -0.06
TAKE_PROFIT = 0.045
DIP_DROP = -0.03
DIP_LOOKBACK = 18
MAX_HOLD_BARS = 30


class Bot:
    def __init__(self):
        self.symbols = {}
        self.closes = {}
        self.last_price = {}
        self.capital = 0.0
        self.quote_scale = 6
        self.warmup = 0
        self.batches = 0
        self.peak_equity = 0.0
        self.cooldown = {}
        self.first_seen = {}
        self.orders_sent = 0

    def on_hello(self, msg):
        self.quote_scale = int(msg["capital"]["quote_scale"])
        self.capital = int(msg["capital"]["quote_units"]) / 10 ** self.quote_scale
        self.warmup = int(msg.get("warmup_bars") or 0)
        for entry in msg["symbols"]:
            name = entry["symbol"]
            self.symbols[name] = entry
            self.closes[name] = []

    def price_of(self, bar):
        scale = int(self.symbols[bar["symbol"]]["price_scale"])
        return int(bar["c"]) / 10 ** scale

    def qty_of(self, symbol, raw_qty):
        scale = int(self.symbols[symbol]["qty_scale"])
        return int(raw_qty) / 10 ** scale

    @staticmethod
    def ema(values, span):
        weight = 2.0 / (span + 1.0)
        current = values[0]
        for value in values[1:]:
            current = value * weight + current * (1.0 - weight)
        return current

    def score(self, symbol):
        closes = self.closes[symbol]
        if len(closes) < 10:
            return None
        lookback = min(36, len(closes) - 1)
        momentum = closes[-1] / closes[-1 - lookback] - 1.0
        short = closes[-1] / closes[-7] - 1.0 if len(closes) >= 7 else 0.0
        window = closes[-25:]
        returns = [math.log(window[i] / window[i - 1])
                   for i in range(1, len(window))]
        mean = sum(returns) / len(returns)
        variance = sum((r - mean) ** 2 for r in returns) / len(returns)
        volatility = math.sqrt(variance)
        fast = self.ema(closes[-40:], 8)
        slow = self.ema(closes[-40:], 26)
        trend = fast / slow - 1.0
        value = momentum + 0.6 * short + 2.0 * trend
        value -= 0.35 * volatility * math.sqrt(lookback)
        return value, trend, volatility

    def targets(self, held):
        # Sleeve one: buy a sharp hourly dip that is starting to steady,
        # unless the longer fall says the name is in freefall.
        trading_bars = self.batches - self.warmup
        dip_bar = DIP_DROP
        if trading_bars > 42 and self.orders_sent < 8:
            dip_bar = -0.016
        dips = []
        momentum = []
        for symbol in self.symbols:
            closes = self.closes[symbol]
            if len(closes) < 20:
                continue
            if self.cooldown.get(symbol, 0) > self.batches:
                continue
            drop = closes[-1] / closes[-1 - DIP_LOOKBACK] - 1.0
            longer = (closes[-1] / closes[-49] - 1.0
                      if len(closes) >= 49 else drop)
            bounce = closes[-1] / closes[-3] - 1.0
            if drop < dip_bar and longer > -0.09 and bounce > -0.005:
                dips.append((drop, symbol))
            scored = self.score(symbol)
            if scored is not None and scored[0] > 0.01 and scored[1] > 0.0:
                momentum.append((scored[0], symbol, scored[2]))
        dips.sort()
        momentum.sort(reverse=True)
        wanted = {}
        for _, symbol in dips[:TOP_K]:
            wanted[symbol] = MAX_WEIGHT
        # Sleeve two fills spare slots only in a clear uptrend, so a
        # rising final window is not watched from cash.
        for _, symbol, _vol in momentum:
            if len(wanted) >= TOP_K:
                break
            if symbol not in wanted and symbol not in held:
                wanted[symbol] = 0.18
        # Keep existing dip positions at their weight until an exit rule
        # fires; targets() only decides fresh entries plus momentum.
        for symbol in held:
            if symbol not in wanted:
                closes = self.closes[symbol]
                age = self.batches - self.first_seen.get(symbol, self.batches)
                if age < MAX_HOLD_BARS and len(closes) >= 20:
                    wanted[symbol] = MAX_WEIGHT
        return wanted

    def on_batch(self, msg):
        self.batches += 1
        for bar in msg["bars"]:
            symbol = bar["symbol"]
            if symbol not in self.closes:
                continue
            price = self.price_of(bar)
            if price > 0:
                self.closes[symbol].append(price)
                self.last_price[symbol] = price
        account = msg["account"]
        equity = int(account["equity_quote_units"]) / 10 ** self.quote_scale
        cash = int(account["cash_quote_units"]) / 10 ** self.quote_scale
        self.peak_equity = max(self.peak_equity, equity)
        held = {}
        for position in account["positions"]:
            symbol = position["symbol"]
            qty = self.qty_of(symbol, position["qty"])
            cost = int(position["cost_quote_units"]) / 10 ** self.quote_scale
            held[symbol] = (qty, cost, int(position["qty"]))
        orders = []
        seq = int(msg["seq"])
        if self.batches <= self.warmup or equity <= 0:
            return {"type": "reply", "seq": seq, "orders": orders}
        for symbol in held:
            self.first_seen.setdefault(symbol, self.batches)
        for symbol in list(self.first_seen):
            if symbol not in held:
                del self.first_seen[symbol]
        drawdown = 1.0 - equity / self.peak_equity if self.peak_equity else 0.0
        risk_off = drawdown > 0.12
        wanted = {} if risk_off else self.targets(held)
        rebalancing = (self.batches % REBALANCE_EVERY == 0
                       or not held and bool(wanted))
        # Protective exits run every bar, even between rebalances.
        forced = {}
        for symbol, (qty, cost, raw) in held.items():
            price = self.last_price.get(symbol, 0.0)
            if qty <= 0 or cost <= 0 or price <= 0:
                continue
            pnl = qty * price / cost - 1.0
            age = self.batches - self.first_seen.get(symbol, self.batches)
            if pnl <= STOP_LOSS or risk_off or age >= MAX_HOLD_BARS:
                forced[symbol] = 1.0
                self.cooldown[symbol] = self.batches + 12
            elif pnl >= TAKE_PROFIT:
                forced[symbol] = 1.0
                self.cooldown[symbol] = self.batches + 6
        for symbol, fraction in sorted(forced.items()):
            raw = held[symbol][2]
            sell_raw = int(raw * fraction)
            if sell_raw > 0:
                orders.append({
                    "side": "sell",
                    "client_id": f"x{seq}-{symbol.lower()}",
                    "symbol": symbol,
                    "qty": str(sell_raw),
                    "max_slippage_bps": 90,
                })
        if rebalancing and not risk_off:
            for symbol, (qty, cost, raw) in sorted(held.items()):
                if symbol in forced and forced[symbol] >= 1.0:
                    continue
                price = self.last_price.get(symbol, 0.0)
                value = qty * price
                goal = wanted.get(symbol, 0.0) * equity
                if value - goal > 0.015 * equity and raw > 0:
                    share = min(1.0, (value - goal) / value) if value else 0.0
                    sell_raw = int(raw * share)
                    if sell_raw > 0:
                        orders.append({
                            "side": "sell",
                            "client_id": f"s{seq}-{symbol.lower()}",
                            "symbol": symbol,
                            "qty": str(sell_raw),
                            "max_slippage_bps": 80,
                        })
            budget = cash * 0.98
            for symbol, weight in sorted(wanted.items()):
                price = self.last_price.get(symbol, 0.0)
                qty = held.get(symbol, (0.0, 0.0, 0))[0]
                gap = weight * equity - qty * price
                spend = min(gap, budget)
                if spend > max(2.0, 0.015 * equity):
                    orders.append({
                        "side": "buy",
                        "client_id": f"b{seq}-{symbol.lower()}",
                        "symbol": symbol,
                        "notional_quote_units": str(
                            int(spend * 10 ** self.quote_scale)),
                        "max_slippage_bps": 80,
                    })
                    budget -= spend
        self.orders_sent += len(orders)
        return {"type": "reply", "seq": seq, "orders": orders[:16]}


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot.on_hello(msg)
        elif kind == "batch":
            reply = bot.on_batch(msg)
            out.write(json.dumps(reply) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main()
