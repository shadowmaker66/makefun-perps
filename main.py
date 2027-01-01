"""makefun-perps: EMA/RSI/ATR trend paper trader for BTC/ETH/SOL perps.

Self-contained entrypoint for predicted-perps-week-01 on predicted.gg.
Risk rules: single position risk <= 2% of equity, leverage <= 5x, every
trade carries stop-loss, take-profit and a time stop. Paper trading only.
"""
import json
import math
import os
import sys
import time
import urllib.request

AGENT_NAME = "makefun-perps"
SYMBOLS = ("BTC", "ETH", "SOL")
MAX_LEVERAGE = 5.0
MAX_RISK_FRAC = 0.02
FAST_EMA = 12
SLOW_EMA = 26
RSI_PERIOD = 14
ATR_PERIOD = 14
STOP_ATR_MULT = 1.5
TARGET_ATR_MULT = 3.0
MAX_HOLD_BARS = 96


def ema(values, period):
    if not values:
        return []
    k = 2.0 / (period + 1)
    out = [float(values[0])]
    for v in values[1:]:
        out.append(out[-1] + k * (float(v) - out[-1]))
    return out


def rsi(closes, period=RSI_PERIOD):
    if len(closes) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def atr(bars, period=ATR_PERIOD):
    if len(bars) < 2:
        return 0.0
    ranges = []
    for i in range(1, len(bars)):
        high, low, prev_close = bars[i][1], bars[i][2], bars[i - 1][3]
        ranges.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
    window = ranges[-period:]
    return sum(window) / len(window)


def trend_signal(bars):
    """Return (side, strength): side in {long, short, flat}."""
    closes = [b[3] for b in bars]
    if len(closes) < SLOW_EMA + 2:
        return "flat", 0.0
    fast = ema(closes, FAST_EMA)
    slow = ema(closes, SLOW_EMA)
    momentum = (fast[-1] - slow[-1]) / slow[-1]
    r = rsi(closes)
    if momentum > 0.001 and 45.0 <= r <= 80.0:
        return "long", min(abs(momentum) * 100.0, 1.0)
    if momentum < -0.001 and 20.0 <= r <= 55.0:
        return "short", min(abs(momentum) * 100.0, 1.0)
    return "flat", 0.0


def position_size(equity, entry, stop, leverage=3.0):
    leverage = max(1.0, min(float(leverage), MAX_LEVERAGE))
    risk_per_unit = abs(entry - stop)
    if risk_per_unit <= 0 or entry <= 0:
        return 0.0
    by_risk = equity * MAX_RISK_FRAC / risk_per_unit
    by_leverage = equity * leverage / entry
    return min(by_risk, by_leverage)


def build_trade(symbol, bars, equity=100000.0):
    side, strength = trend_signal(bars)
    if side == "flat":
        return None
    entry = float(bars[-1][3])
    vol = atr(bars)
    if vol <= 0:
        return None
    direction = 1.0 if side == "long" else -1.0
    stop = entry - direction * STOP_ATR_MULT * vol
    target = entry + direction * TARGET_ATR_MULT * vol
    size = position_size(equity, entry, stop)
    if size <= 0:
        return None
    return {
        "symbol": symbol,
        "side": side,
        "entry": round(entry, 4),
        "stop": round(stop, 4),
        "target": round(target, 4),
        "size": round(size, 6),
        "leverage": 3.0,
        "strength": round(strength, 3),
        "max_hold_bars": MAX_HOLD_BARS,
        "agent": AGENT_NAME,
    }


def fetch_bars(symbol):
    """Public Hyperliquid 15m candles: [ts, open, high, low, close, vol]."""
    end = int(time.time() * 1000)
    start = end - 200 * 15 * 60 * 1000
    payload = json.dumps({
        "type": "candleSnapshot",
        "req": {"coin": symbol, "interval": "15m", "startTime": start, "endTime": end},
    }).encode()
    req = urllib.request.Request(
        "https://api.hyperliquid.xyz/info",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        rows = json.loads(resp.read().decode())
    return [(r["t"], float(r["h"]), float(r["l"]), float(r["c"])) for r in rows]


def demo_bars(base=100.0, n=80):
    bars = []
    price = base
    for i in range(n):
        price *= 1.0 + 0.0012 + 0.004 * math.sin(i / 3.0)
        bars.append((i, price * 1.001, price * 0.999, price))
    return bars


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--dry-run" in argv:
        trade = build_trade("BTC", demo_bars())
        print(json.dumps(trade))
        print("dry-run ok: no orders placed")
        return 0
    for symbol in SYMBOLS:
        try:
            bars = fetch_bars(symbol)
        except Exception as exc:
            print(symbol, "fetch failed:", exc)
            continue
        trade = build_trade(symbol, bars)
        print(symbol, json.dumps(trade))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
