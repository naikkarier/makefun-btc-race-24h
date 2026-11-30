"""Race Day bot: a deterministic 1-minute-bar trader for cbBTC/USDC.

Strategy in short (full write-up in STRATEGY.md):
- Trend lot: spend all cash when the close prints a new 40-bar high
  while the 30-minute return is at least +40 bps (a breakout with real
  momentum behind it). Exit on a 120 bps trailing stop from the peak
  close since entry, or after 480 bars held, so one lot can ride a
  multi-hour trend and still get out before a reversal eats it.
- Dip lot: buy $50 when the 10-minute return dips to -15 bps or worse
  while the close sits above its 60-bar EMA (buy the dip in an uptrend).
  At most one dip lot open at a time; it exits at +30 bps, -15 bps, or
  after 20 bars held. It keeps the bot trading in quiet stretches where
  no breakout fires, at almost no cost, and it can only spend cash the
  trend lot left idle.
- Risk: no new entries past a 10% equity drawdown; flatten everything
  past 20% (far under the 25% guardrail).
- One long-only position, tracked as separate lots so each lot exits by
  its own rule. A small dip-buy lot is added in a second step.

Deterministic: no randomness, no clock, no environment, no files, no
network. Every decision is a pure function of the bars and fills seen.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
MAX_SLIPPAGE_BPS = 100
# Engine minimum: a buy spends at least $1, a partial sell must be worth
# at least $1 at the latest close (1,000,000 quote units).
MIN_NOTIONAL = 1_000_000

# Trend lot parameters.
BREAKOUT_BARS = 40
MOMENTUM_BARS = 30
MOMENTUM_BPS = 40
TRAIL_BPS = 120
MAX_HOLD_BARS = 480
MIN_HISTORY_BARS = 60

# Dip lot parameters.
EMA_SPAN = 60
DIP_BARS = 10
DIP_BPS = 15
SCALP_NOTIONAL = 50_000_000
SCALP_TAKE_BPS = 30
SCALP_STOP_BPS = 15
SCALP_MAX_HOLD = 20

# Risk limits (shares of equity).
HALT_DRAWDOWN = 0.10
FLATTEN_DRAWDOWN = 0.20

BPS = 10_000


class RaceDayBot:
    def __init__(self):
        self.history = []
        self.ema = None
        self.ema_k = 2 / (EMA_SPAN + 1)
        # One open lot per kind: {"qty", "fill_price", "opened_seq", "peak"}.
        self.open_lots = []
        # Orders sent on the previous batch, waiting for their fill:
        # client_id -> lot kind for buys, client_id -> lots for sells.
        self.awaiting_buys = {}
        self.awaiting_sells = {}
        self.best_equity = 0
        self.halted = False

    def _absorb_fills(self, batch):
        """Fold this batch's fills into the lot book."""
        for fill in batch.get("fills", []):
            cid = fill.get("client_id")
            if fill.get("side") == "buy":
                kind = self.awaiting_buys.pop(cid, None)
                if kind is not None and fill.get("status") == "filled":
                    self.open_lots.append({
                        "qty": int(fill["qty"]),
                        "fill_price": int(fill["price"]),
                        "opened_seq": batch["seq"],
                        "peak": int(fill["price"]),
                        "kind": kind,
                    })
            else:
                lots = self.awaiting_sells.pop(cid, [])
                if fill.get("status") == "filled":
                    for lot in lots:
                        if lot in self.open_lots:
                            self.open_lots.remove(lot)

    def _held_qty(self, state):
        held = state.positions.get(SYMBOL)
        return held.qty if held else 0

    def _lots_of(self, kind):
        return [lot for lot in self.open_lots if lot["kind"] == kind]

    def on_batch(self, state, batch):
        if state.warming_up or self.halted:
            return []
        self._absorb_fills(batch)
        bars = [b for b in batch.get("bars", []) if b.get("symbol") == SYMBOL]
        if not bars:
            return []
        close = int(bars[0]["c"])
        self.history.append(close)
        if self.ema is None:
            self.ema = close
        else:
            self.ema = self.ema + self.ema_k * (close - self.ema)
        if state.equity > self.best_equity:
            self.best_equity = state.equity
        drawdown = ((self.best_equity - state.equity) / self.best_equity
                    if self.best_equity else 0)
        qty = self._held_qty(state)
        orders = []
        # Safety: past a 20% drawdown, flatten everything and stop.
        if drawdown > FLATTEN_DRAWDOWN and qty > 0:
            cid = "s%d" % state.seq
            self.awaiting_sells[cid] = list(self.open_lots)
            self.halted = True
            return [{"side": "sell", "symbol": SYMBOL, "qty": qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}]
        # Exits for the trend lot.
        sell_qty = 0
        sell_lots = []
        for lot in self._lots_of("trend"):
            if close > lot["peak"]:
                lot["peak"] = close
            fell_off_peak = (lot["peak"] - close) / lot["peak"] >= TRAIL_BPS / BPS
            too_old = state.seq - lot["opened_seq"] >= MAX_HOLD_BARS
            if fell_off_peak or too_old:
                sell_qty += lot["qty"]
                sell_lots.append(lot)
        # Exits for the dip lot, measured against its exact fill price.
        for lot in self._lots_of("dip"):
            ret = close / lot["fill_price"] - 1
            if (ret >= SCALP_TAKE_BPS / BPS
                    or ret <= -SCALP_STOP_BPS / BPS
                    or state.seq - lot["opened_seq"] >= SCALP_MAX_HOLD):
                sell_qty += lot["qty"]
                sell_lots.append(lot)
        if sell_qty > 0:
            sell_qty = min(sell_qty, qty)
            if sell_qty == qty or state.value(SYMBOL, sell_qty) >= MIN_NOTIONAL:
                cid = "s%d" % state.seq
                self.awaiting_sells[cid] = sell_lots
                orders.append({"side": "sell", "symbol": SYMBOL, "qty": sell_qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS,
                               "client_id": cid})
        # Entries, halted past a 10% drawdown.
        if drawdown <= HALT_DRAWDOWN:
            have_trend = bool(self._lots_of("trend"))
            enough_history = (len(self.history) > max(BREAKOUT_BARS, MOMENTUM_BARS)
                              and state.seq >= MIN_HISTORY_BARS)
            if not have_trend and enough_history:
                prior_high = max(self.history[-BREAKOUT_BARS - 1:-1])
                momentum = (self.history[-1] / self.history[-1 - MOMENTUM_BARS] - 1)
                if close > prior_high and momentum >= MOMENTUM_BPS / BPS:
                    held_value = state.value(SYMBOL, qty)
                    size = state.equity - held_value
                    size = min(size, state.cash)
                    if size >= MIN_NOTIONAL:
                        cid = "b%d" % state.seq
                        self.awaiting_buys[cid] = "trend"
                        orders.append({"side": "buy", "symbol": SYMBOL,
                                       "notional_quote_units": size,
                                       "max_slippage_bps": MAX_SLIPPAGE_BPS,
                                       "client_id": cid})
            # Dip lot: at most one open, only with cash the trend lot left.
            have_dip = bool(self._lots_of("dip"))
            if (not have_dip
                    and not any(o["side"] == "buy" for o in orders)
                    and len(self.history) > DIP_BARS):
                dip = self.history[-1] / self.history[-1 - DIP_BARS] - 1
                if dip <= -DIP_BPS / BPS and close > self.ema:
                    size = min(SCALP_NOTIONAL, state.cash)
                    held_value = state.value(SYMBOL, qty)
                    if size >= MIN_NOTIONAL and held_value + size <= state.equity:
                        cid = "b%d" % state.seq
                        self.awaiting_buys[cid] = "dip"
                        orders.append({"side": "buy", "symbol": SYMBOL,
                                       "notional_quote_units": size,
                                       "max_slippage_bps": MAX_SLIPPAGE_BPS,
                                       "client_id": cid})
        return orders


makefun_bars.run(RaceDayBot().on_batch)
