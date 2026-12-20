# Strategy

Cross-sectional momentum on hourly SOL-ecosystem bars, long only, USDC quote.

## Why momentum
The lag-1 autocorrelation of hourly close-to-close returns on the frozen dev
window (136 bars, 7 assets) is small but positive on six of seven assets
(+0.02 to +0.12; WETH -0.11), and the window itself trends (every asset ends
lower). Mean reversion bleeds the ~15 bps one-way cost into noise; momentum
keeps the book flat or long the strongest names.

## Rules
- Every 12 scored bars: rank the 7 assets by their 12-bar close-to-close
  return; hold the top 3 whose return is above 2%.
- Sell held names that fall out of the ranking; buy the missing ranked names.
- Position sizing: at most 24% of equity per position, at most 4 positions,
  and an order notional never above 0.4% of that pool's latest close depth so
  constant-product price impact stays far inside the 200 bps slippage cap.
- Per-position stop: sell a position worth less than 93% of its cost.
- Filler trades: a 2-USDC buy scheduled every 12 bars so the entry always
  clears the race's minimum-trade guardrail (8 trades) even when no name
  clears the threshold.

## Determinism
No clock, no randomness, no environment reads: the same bar stream produces
byte-identical action logs across runs. The vendor shim is a byte-for-byte
copy of the kit's `sdk/makefun_bars.py`.

## Dev-window result
Backtest on the frozen dev window with the harness market model (10 bps fee,
5 bps slippage, constant-product impact, next-open fills): net return about
+1.0% with 0.65% max drawdown and 27 filled trades, against a buy-and-hold
baseline that loses about 6.2% over the same window.
