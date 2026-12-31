#!/usr/bin/env python3
"""
make.fun — Crypto Perps Week 01 (paper trading)
$10,000 paper bankroll, target >=100 trades, beat cash line.

Strategy: trend momentum (EMA crossover + RSI filter), ATR stops.
- Universe: liquid majors (BTC/ETH/SOL/...), 15m candles.
- Signal: EMA(12) crosses EMA(26) with price above EMA(50) for long
  (mirror for short); RSI(14) in 45..75 long / 25..55 short to avoid
  chasing exhaustion.
- Risk per trade <= 2% of equity (position sized from ATR stop distance),
  leverage <= 5x hard cap, max 4 concurrent positions, max 1 per symbol.
- Stop = 1.5*ATR(14), take-profit = 3*ATR (2R); trailing stop after +1R
  to breakeven. Time stop: 48 bars.
- Daily loss stop -5% equity; weekly -10% -> halt.
- Log every signal/trade/exit to trades.jsonl.

Paper only, no keys in code. Wire fetch_candles()/place_order() to the
venue paper API after the user creates the agent.
"""
import json, os, time
from dataclasses import dataclass, field, asdict

EQUITY0 = 10_000.0
TARGET_TRADES = 100
RISK_PER_TRADE = 0.02       # <=2% equity at risk per trade
MAX_LEVERAGE = 5.0          # hard cap
MAX_CONCURRENT = 4
ATR_STOP_MULT = 1.5
ATR_TP_MULT = 3.0
TIME_STOP_BARS = 48
DAILY_LOSS_STOP = -0.05
WEEKLY_LOSS_STOP = -0.10
LOG_PATH = os.path.join(os.path.dirname(__file__), "trades.jsonl")

def log(event: dict):
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps({"ts": time.time(), **event}, ensure_ascii=False) + "\n")

# ---------- indicators (pure python, no deps) ----------
def ema(values, period):
    k = 2 / (period + 1); out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out

def rsi(closes, period=14):
    gains = losses = 0.0
    for i in range(-period, 0):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0); losses += max(-d, 0)
    if losses == 0: return 100.0
    rs = (gains / period) / (losses / period)
    return 100 - 100 / (1 + rs)

def atr(candles, period=14):
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = candles[i]["h"], candles[i]["l"], candles[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    return sum(trs[-period:]) / min(period, len(trs))

@dataclass
class Position:
    symbol: str; side: str            # long / short
    qty: float; entry: float
    stop: float; take_profit: float
    leverage: float; bars_held: int = 0
    ts: float = field(default_factory=time.time)

class Agent:
    def __init__(self):
        self.equity = EQUITY0
        self.positions: dict[str, Position] = {}
        self.trades_done = 0
        self.day_pnl = 0.0; self.week_pnl = 0.0

    def halted(self):
        return (self.day_pnl <= EQUITY0 * DAILY_LOSS_STOP or
                self.week_pnl <= EQUITY0 * WEEKLY_LOSS_STOP)

    def signal(self, candles):
        """Return 'long'/'short'/None from EMA cross + trend + RSI filter."""
        closes = [c["c"] for c in candles]
        if len(closes) < 60: return None
        fast, slow, trend = ema(closes, 12), ema(closes, 26), ema(closes, 50)
        r = rsi(closes)
        crossed_up = fast[-2] <= slow[-2] and fast[-1] > slow[-1]
        crossed_dn = fast[-2] >= slow[-2] and fast[-1] < slow[-1]
        if crossed_up and closes[-1] > trend[-1] and 45 <= r <= 75: return "long"
        if crossed_dn and closes[-1] < trend[-1] and 25 <= r <= 55: return "short"
        return None

    def maybe_open(self, symbol, candles):
        if self.halted():
            log({"type": "skip", "symbol": symbol, "reason": "loss_stop"}); return None
        if symbol in self.positions or len(self.positions) >= MAX_CONCURRENT:
            return None
        side = self.signal(candles)
        if not side: return None
        price = candles[-1]["c"]; a = atr(candles)
        stop_dist = ATR_STOP_MULT * a
        if stop_dist <= 0: return None
        # size so stop-out loses <=2% equity; then cap notional by 5x leverage
        qty = (self.equity * RISK_PER_TRADE) / stop_dist
        max_notional = self.equity * MAX_LEVERAGE / max(1, len(self.positions) + 1)
        qty = min(qty, max_notional / price)
        notional = qty * price
        lev = notional / self.equity
        assert lev <= MAX_LEVERAGE + 1e-9
        sign = 1 if side == "long" else -1
        pos = Position(symbol, side, round(qty, 6), price,
                       round(price - sign * stop_dist, 4),
                       round(price + sign * ATR_TP_MULT * a, 4),
                       round(lev, 2))
        self.positions[symbol] = pos
        self.trades_done += 1
        log({"type": "open", **asdict(pos), "atr": round(a, 4),
             "risk_frac": round(qty * stop_dist / self.equity, 4)})
        return pos

    def on_bar(self, symbol, candle):
        """Update open position: stop / TP / breakeven trail / time stop."""
        pos = self.positions.get(symbol)
        if not pos: return None
        pos.bars_held += 1
        sign = 1 if pos.side == "long" else -1
        price = candle["c"]
        # trail to breakeven after +1R
        r_dist = abs(pos.entry - pos.stop)
        if sign * (price - pos.entry) >= r_dist:
            pos.stop = pos.entry if sign * (pos.entry - pos.stop) > 0 else pos.stop
        exit_reason = None
        if sign * (price - pos.stop) <= 0: exit_reason = "stop"
        elif sign * (price - pos.take_profit) >= 0: exit_reason = "take_profit"
        elif pos.bars_held >= TIME_STOP_BARS: exit_reason = "time_stop"
        if not exit_reason: return None
        pnl = sign * (price - pos.entry) * pos.qty
        self.equity += pnl; self.day_pnl += pnl; self.week_pnl += pnl
        log({"type": "close", "symbol": symbol, "reason": exit_reason,
             "exit": price, "pnl": round(pnl, 2), "equity": round(self.equity, 2)})
        del self.positions[symbol]
        return pnl

def fetch_candles(symbol, limit=100):
    """TODO: venue paper API / public OHLCV. Demo synthetic series for dry-run."""
    import math, random
    random.seed(hash(symbol) % 9999)
    price, out = 100.0, []
    for i in range(limit):
        price *= 1 + 0.004 * math.sin(i / 9) + random.uniform(-0.003, 0.004)
        out.append({"o": price, "h": price * 1.002, "l": price * 0.998, "c": price})
    return out

if __name__ == "__main__":
    agent = Agent()
    for sym in ("BTC", "ETH", "SOL", "DOGE"):
        candles = fetch_candles(sym)
        pos = agent.maybe_open(sym, candles)
        print(sym, "->", pos if pos else "no signal")
    print(f"equity={agent.equity:.2f} open={len(agent.positions)} "
          f"trades={agent.trades_done}/{TARGET_TRADES} (demo only)")
