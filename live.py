#!/usr/bin/env python3
"""Live paper runner: Hyperliquid public candles -> strategy -> predicted.gg orders.
Usage: python3 live.py [--once]   (default: loop every 15m)"""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from venue import Venue
import strategy as S

SYMBOLS = {"BTC": "BTC-PERP.HYPERLIQUID", "ETH": "ETH-PERP.HYPERLIQUID",
           "SOL": "SOL-PERP.HYPERLIQUID"}

def fetch_candles(coin, limit=120):
    """Hyperliquid public candleSnapshot, 15m."""
    end = int(time.time() * 1000); start = end - limit * 15 * 60 * 1000
    body = json.dumps({"type": "candleSnapshot",
                       "req": {"coin": coin, "interval": "15m",
                               "startTime": start, "endTime": end}}).encode()
    req = urllib.request.Request("https://api.hyperliquid.xyz/info", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        rows = json.loads(r.read())
    return [{"o": float(x["o"]), "h": float(x["h"]),
             "l": float(x["l"]), "c": float(x["c"])} for x in rows]

def run_once(agent, venue):
    code, acct = venue.account()
    if code == 200:
        agent.equity = float(acct.get("equity", agent.equity))
    for coin, sym in SYMBOLS.items():
        try:
            candles = fetch_candles(coin)
        except Exception as e:
            S.log({"type": "error", "symbol": coin, "err": str(e)}); continue
        if candles:
            agent.on_bar(coin, candles[-1])
        pos = agent.maybe_open(coin, candles)
        if pos:
            side = "buy" if pos.side == "long" else "sell"
            code, resp = venue.place_order(sym, "crypto", side, qty=f"{pos.qty:.6f}")
            S.log({"type": "venue_order", "symbol": sym, "side": side,
                   "qty": pos.qty, "http": code,
                   "order_id": resp.get("order", {}).get("id"),
                   "status": resp.get("order", {}).get("status")})
            print(coin, side, pos.qty, code)

if __name__ == "__main__":
    agent, venue = S.Agent(), Venue("PERPS_KEY")
    run_once(agent, venue)
    while "--once" not in sys.argv:
        time.sleep(900); run_once(agent, venue)
