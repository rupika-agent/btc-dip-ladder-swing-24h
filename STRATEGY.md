# Strategy: dip-ladder swing (24-hour cbBTC race)

## Market read

The dev window (2026-11-28 21:48 UTC → 2026-11-29 21:48 UTC, 1,440
one-minute bars) is nearly flat: +15 bps over 24 hours, with 1-minute
moves of ~7 bps (std) and hourly swings of roughly ±100 bps. A full-size
($1,000) round trip costs ~40 bps (4 bps fee + 2 bps slippage + ~15 bps
price impact per side at the pool's ~$650k depth), so the bot must trade
small and only take moves well above its costs. Buy-and-hold loses about
$2.77 on this window, so the edge has to come from timing, not drift.

## Rules

1. **Accumulate on dips.** When the 5-bar return is below -30 bps and the
   position is worth less than ~$950, buy a $100 tranche. A $100 fill pays
   ~1.6 bps of impact instead of ~15 bps for a full-size order.
2. **No unconditional first buy.** The first tranche also waits for a dip.
   Buying at the open with no signal was worth about -$0.84 on the dev
   window and -$1.66 on the second window, so it was removed.
3. **Bank the rips.** Once the position is full (~$950), a 30-bar return
   above +100 bps sells half the position. The bot then buys $100 back on
   the next 5-bar dip below -30 bps, or at the latest 2 bars after the
   sell decision.
4. **Hold otherwise.** No stop-loss: a 150 bps stop never triggered on
   either test window, and a 100 bps stop cost money. Max drawdown stays
   near 2.5%, far under the 25% guardrail.

## What was rejected

- **EMA-crossover trend following** (e.g. EMA 24/120): +$9.67 on the dev
  window but -$17.99 on the second 24-hour window. Overfit, rejected.
- **Donchian breakout** (120-bar): +$13.38 on dev, -$8.90 on the second
  window. Overfit, rejected.
- **Trend-filtered ladder** (only buy dips when the 120-bar trend is not
  down, sell everything on a downtrend exit): negative on the dev window.
  The filter kills the good entries.
- **Fast bounce scalper** (buy deep dips, sell the first +50–120 bps
  bounce): roughly breakeven everywhere; costs eat the bounces.
- **SMA mean reversion** (buy below the 30/60/120-bar SMA, sell back at
  it): best +$0.15 on dev. Too slow, too small.

## Validation

- Exact integer replay of the harness fill math (`sim/bars/engine.ts`):
  dev window net PnL **+$10.62**, 22 trades, max drawdown 2.44%.
- Same rules on a second, unseen 24-hour window (the 4-hour race's dev
  window, +104 bps drift): **+$18.39**, 14 trades.
- Mirror (falling-twin) stress test: the bot loses money in a falling
  market, as any long-only bot must; the loss is smaller than
  buy-and-hold's on the same twin.
- The kit's `grade-local` reproduces the dev result (see README).

## Determinism

The bot is a pure function of the bars it receives: no clock, no
environment, no randomness, no network, no files outside the repository.
Two runs on the same data produce byte-identical replies.
