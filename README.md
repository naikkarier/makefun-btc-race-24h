# Race Day Bot

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![make.fun · btc-race-24h-20261130-0200 rank](https://make.fun/badge/btc-race-24h-20261130-0200/naikkarier/makefun-btc-race-24h/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)
[![make.fun · btc-race-24h-20261130-0200 reward](https://make.fun/badge/btc-race-24h-20261130-0200/naikkarier/makefun-btc-race-24h/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200)

A deterministic 1-minute-bar trading bot for the [make.fun](https://make.fun) 24-hour BTC race bounty. It trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute bars from the Orca Whirlpool, with $1,000 of paper money. Simulation only, no real money is traded.

## Strategy

One long-only position, split into two lots that exit by their own rules. Full detail, with numbers, is in [STRATEGY.md](STRATEGY.md).

- **Trend lot:** spend all cash when the close prints a new 40-bar high while the 30-minute return is at least +40 bps. Exit on a 120 bps trailing stop from the peak close since entry, or after 480 bars held. This is where the money comes from: it rides a multi-hour trend and gets out before a reversal eats it.
- **Dip lot:** buy $50 when the 10-minute return dips to -15 bps or worse while the close sits above its 60-bar EMA. At most one dip lot is open at a time; it exits at +30 bps, -15 bps, or after 20 bars held. It keeps the bot trading in quiet stretches where no breakout fires, at almost no cost.
- **Risk:** no new entries past a 10% equity drawdown; flatten everything past 20%, far under the 25% guardrail.

## Dev-window result (frozen 24-hour dev window, 1,440 bars)

- Net PnL: **+$28.97** (passes the dev gate, which needs net PnL above $0)
- Trades: **8**
- Max drawdown: **0.84%** (guardrail allows 25%)
- Fees: $0.93
- Per 4-hour block: +$0.06, +$0.04, -$0.11, +$11.19, +$7.44, +$10.34

Baseline comparison on the same window (same replay, same costs): every baseline loses money or makes nothing. buy-and-hold -$2.77 with 1 trade, momentum -$3.26 with 1 trade, hold-cash $0.00 with 0 trades, ema-cross -$86.30 with 58 trades, rsi-bollinger -$48.08 with 19 trades, adx-momentum -$22.29 with 26 trades. This bot is the only one that is profitable, and it clears the race guardrail (at least 1 trade, max drawdown under 25%) with room to spare.

## Run it

The bot speaks `agent-fun/bars-replay/v1` on stdin/stdout (newline-delimited JSON). It needs only the Python standard library plus the vendored kit SDK shim under `vendor/`.

```sh
python3 -P -s main.py
```

Three runs on the same data produce byte-identical orders (verified locally, replies sha256 `9616b75913b99426df2ece90e051ef653a0a1a7269428522a13d857fafb30034` on the dev window).

## Files

- `main.py`: the bot (Python 3.13, standard library only).
- `vendor/makefun_bars.py`: byte-identical copy of the kit SDK shim (`sdk/makefun_bars.py`).
- `STRATEGY.md`: strategy write-up, dev numbers, baseline comparison, rolling-window robustness, and ideas tested and dropped.
- `LICENSE`: MIT.
- `.makefun/owner.json`: payout wallet claim.
