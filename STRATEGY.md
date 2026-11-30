# Strategy: selective trend lot plus a small dip lot

## What the market looks like

The dev window is 1,440 one-minute bars of cbBTC/USDC (24 hours, 0 gaps).
Price starts near $59,200 and ends near $59,291 (+15 bps overall), but the
path is not flat: the first 8 hours drift in a 50 bps range, then a drop of
about 200 bps over 4 hours, then a rally of about 290 bps over the next
4 hours, then a fall of about 150 bps into the close. 348 bars (24%) are
completely flat: the pool trades only a few times a minute, so the price
moves in steps. Pool depth runs $507k to $1,040k, median about $653k.

Costs decide everything here. A full-size round trip pays about 26 bps
(4 bps fee each way, 2 bps slippage each way, plus price impact against
a pool depth near $650k). At the $50 dip-lot size the round trip costs
about 14 bps. One-minute returns have a standard deviation of only
6.84 bps, so a trade must catch a move well above 14 bps to profit.
Measured edges are small: 1-minute returns show mild positive
autocorrelation at lag 1 (0.05), 10-minute momentum is near zero (0.04),
but 30-minute momentum is clearly positive (+0.25): a strong half-hour
move tends to keep going. The money is in the rare big directional
moves, not in the noise, so the bot waits for a strong breakout and
then rides it with a wide trailing stop.

## The bot

One long-only position, tracked as separate lots so each lot can exit by
its own rule. All orders use max_slippage_bps 100. No randomness, no
clock, no environment, no files, no network: every decision is a pure
function of the bars and fills seen.

### Trend lot (the money)

- Entry: from bar 60 on, spend all cash when the close makes a new
  40-bar high while the 30-minute return is at least +40 bps. The
  60-bar minimum history skips the cold-start false breakouts at the
  start of a window.
- Exit: sell the whole lot when the close falls 120 bps below the peak
  close since entry (trailing stop), or after 480 bars held.
- Why these numbers: the 40 bps momentum threshold is what separates
  the real rally from the false breakouts. At 35 bps the bot also buys
  an early false breakout (bar 259) and gives back about $16; at 50 bps
  it enters the same rally a little later for about the same money.
  A 120 bps trailing stop survives the rally's pullbacks (an 80 bps
  stop exits early and costs about $16); 100 to 140 bps all behave the
  same on this window, so 120 sits in the middle of a flat plateau.
  Hold 450 to 540 bars is also a plateau (+$24 to +$30); 480 is its
  middle. Full-size (100% of equity) beats 85% by about $4 on the
  rally, and the dip lot below only ever spends cash the trend lot
  left idle, so nothing is lost by sizing the trend lot at 100%.

### Dip lot (the activity)

- Entry: buy $50 when the 10-minute return dips to -15 bps or worse
  while the close sits above its 60-bar EMA (buy the dip in an
  uptrend). At most one dip lot open at a time.
- Exit: sell the lot at +30 bps, -15 bps, or after 20 bars held,
  measured against its exact fill price.
- Why these numbers: the dip lot is insurance, not profit. On the dev
  window it nets about $0.00 over 3 round trips, but it is what keeps
  the bot trading in stretches where no breakout fires: on rolling
  240-bar windows the full bot makes at least 1 trade in 18 of 21,
  against 9 of 21 for the trend lot alone, and the trend lot alone
  completes a round trip in 0 of 21. A $50 size halves its cost versus $100 (about
  $0.07 on the full window instead of $0.16) while still counting as
  a trade for the guardrail. The rip entry from the earlier 4-hour bot
  (a 5-minute jump while volatility runs high) was tested and dropped:
  it adds nothing on this window.

### Risk

- No new entries past a 10% equity drawdown from the peak.
- Flatten everything and stop past a 20% drawdown, far under the 25%
  guardrail. Neither trigger fired on the dev window.

## Dev-window result

Verified by driving the real `main.py` over the `agent-fun/bars-replay/v1`
protocol with an exact integer replica of the kit harness fill model
(fee 4 bps, slippage 2 bps, constant-product impact against each bar's
open depth, fills at the next bar's open). The replica was validated
against the official `grade-local` on the ema-cross baseline: identical
net PnL (-$86.30), trades (58), max drawdown (9.09%), and fees ($22.03).
The official grader itself could not be run on this Python bot here
(this VM has Python 3.12.3 only and no docker; `grade-local` needs
python3.13 on PATH or docker), so run it before submitting to confirm
these numbers on the server's own path.

- Net PnL: **+$28.97** (28,965,070 micro-USDC; dev gate needs above $0)
- Trades: **8** (filled orders, flatten excluded)
- Max drawdown: **0.84%** (guardrail allows 25%)
- Fees: $0.93
- Rejected orders: 0
- Net PnL per 4-hour block: +$0.06, +$0.04, -$0.11, +$11.19, +$7.44, +$10.34
- Determinism: three runs produce byte-identical orders (replies sha256
  `9616b75913b99426df2ece90e051ef653a0a1a7269428522a13d857fafb30034`).

Trades on the dev window (fills at the next bar's open):

| Lot | Buy fill | Sell fill | Net |
| --- | --- | --- | --- |
| Dip | bar 24, $59,247.01 | bar 45, $59,368.37 | +$0.06 |
| Dip | bar 463, $59,404.19 | bar 484, $59,527.24 | +$0.06 |
| Dip | bar 592, $59,511.39 | bar 602, $59,402.29 | -$0.13 |
| Trend | bar 792, $58,750.52 ($999.99) | bar 1273, $60,501.08 ($1,028.97) | +$28.98 |

The trend lot caught the big rally: it bought the breakout at $58,750
and sold on its 480-bar hold limit at $60,501, a +297 bps move. The dip
lots together net about $0.00, exactly their job.

## Baseline comparison (same dev window, same replay)

| Bot | Net PnL | Trades | Max drawdown |
| --- | --- | --- | --- |
| **this bot** | **+$28.97** | **8** | **0.84%** |
| hold-cash | $0.00 | 0 | 0.00% |
| buy-and-hold | -$2.77 | 1 | 2.78% |
| momentum | -$3.26 | 1 | 2.78% |
| adx-momentum | -$22.29 | 26 | 2.53% |
| rsi-bollinger | -$48.08 | 19 | 4.81% |
| ema-cross | -$86.30 | 58 | 9.09% |

Every baseline loses money or makes nothing on this window. This bot is
the only one that is profitable, and it clears the race guardrail (at
least 1 trade, max drawdown under 25%) with room to spare.

## Rolling-window robustness

Fresh bot instance per window, driven through the same replay driver:

- 480-bar windows, step 120 (9 windows): profitable in 6 of 9, at
  least 1 trade in 9 of 9, sum +$57.78, worst window -$7.07, worst
  max drawdown 1.72%.
- 240-bar windows, step 60 (21 windows): profitable in 11 of 21, at
  least 1 trade in 18 of 21, sum +$33.54, worst window -$2.92, worst
  max drawdown 1.30%.

The profitable windows are the ones that contain the big rally; the
losing ones are false breakouts into the late-window fall, each bounded
near -$7. Quiet windows make about $0.00 on a few dip trades. The bot
does not depend on the full window to trade: it trades in every 480-bar
window and in 18 of 21 240-bar windows.

## Race-window outlook (honest)

The race window is a single unseen 24 hours, so no dev number predicts
it. The bot's edge is one shape: a strong 30-minute momentum breakout
that keeps running. If the race window has one such move, the trend lot
rides it at full size and the bot should finish well up; if the window
is flat, the dip lot trades a few times near breakeven and the bot
finishes near $0.00; if the window chops with repeated false breakouts,
each costs up to about $12 (the 120 bps trailing stop plus costs), and
a few of those in a row would put the bot a few tens of dollars down.
The 20% flatten rule caps the worst case far under the 25% guardrail.

## What did not work (tested and dropped)

- EMA crossover trend following (8/21 and 12/96 variants): -$11 to
  -$14 on the earlier 4-hour window, whipsawed by 1-minute noise; the
  same shape loses on this window too (ema-cross baseline -$86.30).
- A second, faster trend lot (120-bar high, 60-minute momentum,
  120 bps trail, 120-bar hold): it enters during the drop and blocks
  the selective lot from entering the rally, cutting the full-window
  result from +$28.69 to about +$16 and the worst 480-bar window to
  -$16.65. One trend lot only.
- A 60-minute momentum entry as a second core: same blocking problem,
  full window falls to +$11.60.
- Lower momentum threshold (25 to 30 bps): more trades (8 to 12) but
  the extra entries are false breakouts; full window falls to -$10
  to -$17.
- Longer holds (600 to 1440 bars): the rally fades and the trailing
  stop gives back about $12; 480 bars is the plateau.
- Rip-buying (a 5-minute jump while volatility runs high): adds no
  trades that make money on this window, so it was dropped; the dip
  entry alone does the insurance job.
- Ladder/grid buying (tested on the earlier 4-hour window): reaches
  many trades but loses $2 to $9 per 24 hours to stop-outs, so it was
  not carried over.
- Averaging down with several dip lots open at once (tested on the
  earlier 4-hour window): turns a near-breakeven dip lot into a
  money loser, so only one dip lot is ever open.

## Bugs found and fixed during verification

1. Minimum-notional constant (bot only): the first build copied the
   earlier bot's $100 minimum notional, which silently blocked the
   $50 dip lot from ever sending an order, so the first driver run
   showed only 2 trades. Fixed by setting the minimum to the engine's
   real $1 (1,000,000 quote units); the dip lot then fired as designed
   and the result moved from +$28.97 over 2 trades to +$28.97 over
   8 trades with the dip lots netting about $0.00.
2. Lot-opened sequence (simulator only): the search harness stamped a
   lot with its decision bar while the real bot stamps the fill bar,
   one bar later, so the 480-bar hold exit lands one bar later in the
   real bot. The driver numbers above are the real ones; the search
   numbers were used only to rank candidates.
