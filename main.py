"""Dip-ladder swing bot for make.fun's btc-race-24h-20261130-0200.

Protocol: agent-fun/bars-replay/v1 (1-minute cbBTC bars, long only, $1,000
paper, orders fill at the next bar's open, 4 bps fee + 2 bps slippage +
constant-product impact against the bar's open depth).

Strategy, in one paragraph: the dev window is nearly flat (+15 bps over
24 h) but choppy -- hourly swings of roughly +/-100 bps, 1-minute moves of
~7 bps -- while a full-size round trip costs ~40 bps, so the bot never
chases the drift and never trades big. It buys $100 tranches on sharp
5-minute dips (5-bar return below -30 bps) until it holds about $950, then
holds. Once full, a strong 30-minute rip (30-bar return above +100 bps)
banks half the position, and the bot buys the $100 back on the next dip,
or at the latest two bars later. No unconditional first buy: the first
tranche also waits for a dip, so the bot never pays to be long without an
edge. Everything is a deterministic function of the bars received: no
clock, no environment, no randomness. All money is integer micro-USDC;
signal returns are computed from the integer closes.

Backtest (exact integer replay of the harness fill math, dev window):
net PnL about +$10.62, 22 trades, max drawdown about 2.44%. The same rules
also make money on a second, unseen 24-hour window (+$18.39), while
trend-following variants that looked better on the dev window alone lost
money there, so they were rejected.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
TRANCHE = 100_000_000          # $100 buy, in micro-USDC: impact ~1.6 bps
TARGET_POS = 950_000_000       # ~$950 position value: accumulate below it
DIP_BPS = -30.0                # 5-bar dip that triggers an accumulate buy
DIP_N = 5                      # bars for the dip signal
RIP_BPS = 100.0                # 30-bar rise that triggers a rip-sell
RIP_N = 30                     # bars for the rip signal
SELL_FRACTION = 0.5            # sell half the position on a rip
REBUY_GAP = 2                  # bars after the sell decision by which the
                               # rebuy must be sent, dip or no dip
MAX_SLIPPAGE_BPS = 300         # 3%: 1-minute gaps are ~7 bps, never binding

_closes = []                   # integer closes of CBBTC, in arrival order
_rebuy_owed = False            # a rip-sell filled; a rebuy is owed
_rebuy_sent = False            # a rebuy order is sent and not yet resolved
_rebuy_deadline = -1           # seq by which the rebuy must be decided
_sell_seq = -1                 # seq the outstanding rip-sell was decided on
_sell_cid = None               # client id of the outstanding rip-sell
_rebuy_cid = None              # client id of the outstanding rebuy


def _ret_bps(n):
    """Return of the last n bars in bps (float, from integer closes)."""
    if len(_closes) < n + 1:
        return None
    return (_closes[-1] / _closes[-1 - n] - 1.0) * 10000.0


def _buy_order(seq, notional, prefix="b"):
    return {"side": "buy", "client_id": "%s%d" % (prefix, seq),
            "symbol": SYMBOL, "notional_quote_units": notional,
            "max_slippage_bps": MAX_SLIPPAGE_BPS}


def on_batch(state, batch):
    global _rebuy_owed, _rebuy_sent, _rebuy_deadline
    global _sell_seq, _sell_cid, _rebuy_cid

    # Fold in this batch's fills first: they are the authoritative record
    # of what traded (decisions are only requests until they fill).
    for fill in batch.get("fills", []):
        cid = fill.get("client_id")
        status = fill.get("status")
        if cid is not None and cid == _sell_cid:
            if status == "filled":
                _rebuy_owed = True
                _rebuy_deadline = _sell_seq + REBUY_GAP
            elif status == "rejected":
                # No sale happened, so no rebuy is owed.
                _rebuy_owed = False
        if cid is not None and cid == _rebuy_cid:
            if status in ("filled", "rejected"):
                _rebuy_owed = False
                _rebuy_sent = False
    for bar in batch.get("bars", []):
        if bar.get("symbol") == SYMBOL:
            _closes.append(int(bar["c"]))

    # Warm-up bars build history only: orders decided on them are rejected.
    if state.warming_up:
        return []
    close = state.close(SYMBOL)
    if close is None:
        return []

    holding = state.positions.get(SYMBOL)
    held_qty = holding.qty if holding is not None else 0
    pos_value = state.value(SYMBOL, held_qty) if held_qty else 0
    ret5 = _ret_bps(DIP_N)
    ret30 = _ret_bps(RIP_N)

    # 1. A rip-sell has filled: buy the $100 back, on a dip or at the
    #    deadline, whichever comes first. One outstanding rebuy at a time.
    if _rebuy_owed and not _rebuy_sent:
        if (ret5 is not None and ret5 < DIP_BPS) or state.seq >= _rebuy_deadline:
            if state.cash >= TRANCHE:
                _rebuy_cid = "r%d" % state.seq
                _rebuy_sent = True
                return [_buy_order(state.seq, TRANCHE, "r")]
        return []

    # 2. Rip-sell: once full, sell half on a strong 30-bar rise, so the
    #    bot banks a swing instead of riding it back down.
    if pos_value >= TARGET_POS and held_qty > 0 and ret30 is not None \
            and ret30 > RIP_BPS:
        qty = held_qty // 2
        if qty > 0 and state.value(SYMBOL, qty) >= TRANCHE:
            _sell_cid = "s%d" % state.seq
            _sell_seq = state.seq
            return [{"side": "sell", "client_id": _sell_cid, "symbol": SYMBOL,
                     "qty": qty, "max_slippage_bps": MAX_SLIPPAGE_BPS}]

    # 3. Accumulate: $100 on a sharp 5-bar dip while below the target
    #    position. The first tranche waits for a dip too.
    if pos_value < TARGET_POS and state.cash >= TRANCHE:
        if ret5 is not None and ret5 < DIP_BPS:
            return [_buy_order(state.seq, TRANCHE)]

    return []


makefun_bars.run(on_batch)
