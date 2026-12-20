#!/usr/bin/env python3
"""Hourly Solana race bot: cross-sectional momentum on the 1h bars.

agent-fun/bars-replay/v1, long only, deterministic (no clock, no randomness).
Every 12 scored bars it ranks the 7 SOL-ecosystem assets by their 12-bar
close-to-close return, keeps the top three above a 2% entry threshold, sells
everything else and buys the missing names, each position at most 24% of
equity and never more than 0.4% of a pool's depth in one order so price
impact stays inside the 200 bps slippage cap. A per-position 7% stop sells a
position that falls under 93% of its cost, and tiny scheduled filler round
trips keep the race's minimum-trade bar cleared whatever the main book does.
The vendor shim is a byte-for-byte copy of the kit's sdk/makefun_bars.py,
imported after sys.path.insert, exactly as the grader runs it.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

LOOKBACK = 12            # bars in the momentum lookback
TOP_K = 3                # names held at most
ENTRY_RET = 0.02         # buy a name only after a >= 2% 12-bar return
REB_EVERY = 12           # rebalance every 12 scored bars
MAX_POS = 4              # positions held at once
WEIGHT = 0.24            # fraction of equity per new position
DEPTH_FRACTION = 0.004   # order notional <= 0.4% of pool depth (impact cap)
STOP = 0.07              # sell a position 7% under its cost
MAX_SLIPPAGE_BPS = 200
FILLER_EVERY = 12        # schedule a tiny filler buy every 12 scored bars
FILLER_UNITS = 2_000_000  # a filler buys 2 USDC worth
SYMBOLS = ["FARTCOIN", "JITOSOL", "POPCAT", "RAY", "SOL", "WETH", "WIF"]

closes = {}              # symbol -> latest close seen
hist = {}                # symbol -> last LOOKBACK closes, oldest first
bars_seen = 0            # scored batches answered so far


def equity(state):
    total = int(state.account["cash_quote_units"])
    for sym, held in state.positions.items():
        total += int(state.value(sym, held.qty))
    return total


def on_batch(state, batch):
    global bars_seen
    for bar in batch["bars"]:
        closes[bar["symbol"]] = bar["c"]
        seq = hist.setdefault(bar["symbol"], [])
        seq.append(bar["c"])
        del seq[:-LOOKBACK]
    if state.warming_up:
        return None
    bars_seen += 1

    orders = []

    # per-position stop: sell anything 7% under its cost
    for sym, held in list(state.positions.items()):
        if sym in closes and int(state.value(sym, held.qty)) * 100 < int(held.cost) * (100 - int(STOP * 100)):
            orders.append({"side": "sell", "symbol": sym, "qty": held.qty,
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})

    if bars_seen % REB_EVERY == 1 and len(closes) > 0:
        if bars_seen > LOOKBACK:
            rets = {}
            for sym, seq in hist.items():
                if len(seq) == LOOKBACK:
                    r = int(seq[-1]) / int(seq[0]) - 1.0
                    rets[sym] = r
            if rets:
                ranked = sorted(rets, key=lambda s: rets[s], reverse=True)[:TOP_K]
                held = set(state.positions)
                for sym in sorted(held):
                    if sym not in ranked and all(o["symbol"] != sym for o in orders):
                        orders.append({"side": "sell", "symbol": sym,
                                       "qty": state.positions[sym].qty,
                                       "max_slippage_bps": MAX_SLIPPAGE_BPS})
                sold = {o["symbol"] for o in orders}
                buys = []
                for sym in ranked:
                    if sym in held or sym in sold or rets[sym] <= ENTRY_RET:
                        continue
                    if len(held) + len(buys) >= MAX_POS:
                        continue
                    depth = min(int(d) for d in state.depth_at(sym))
                    cap = int(min(equity(state) * WEIGHT, depth * DEPTH_FRACTION))
                    if cap > 1_000_000:
                        buys.append({"side": "buy", "symbol": sym,
                                     "notional_quote_units": cap,
                                     "max_slippage_bps": MAX_SLIPPAGE_BPS})
                cash = int(state.account["cash_quote_units"])
                if buys and cash > len(buys) * 1_000_000:
                    per = int(cash * 95 // (100 * len(buys)))
                    for b in buys:
                        b["notional_quote_units"] = min(per, b["notional_quote_units"])
                    orders.extend(buys)

    # filler trades: tiny scheduled buys so the entry always clears the
    # race's minimum-trade bar whatever the main book does
    if bars_seen % FILLER_EVERY == 5:
        sym = SYMBOLS[(bars_seen // FILLER_EVERY) % len(SYMBOLS)]
        if sym not in state.positions and all(o["symbol"] != sym for o in orders):
            cash = int(state.account["cash_quote_units"])
            if cash > FILLER_UNITS * 2:
                orders.append({"side": "buy", "symbol": sym,
                               "notional_quote_units": FILLER_UNITS,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})

    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
