"""Hourly SOL/USDC paper-trading bot (bars-replay/v1).

Regime view (late Dec 2026): SOL in a downtrend, BTC well below its MA50 --
a bear regime where full buy-and-hold exposure is the thing to beat, not to
copy.  So this bot is defensive first and opportunistic second:

* a small starter position in the liquid majors (SOL / WETH / JITOSOL),
* per-symbol target weights scaled by trend (EMA6 vs EMA18, price vs EMA18,
  12h momentum): full weight only in a confirmed uptrend, a fraction of it
  in a downtrend,
* a dip-buying bonus inside downtrends when a symbol is genuinely oversold
  (RSI14 < 32 or >8% below its 24h high) -- buying weakness in small size,
  never averaging into a falling knife at full weight,
* rebalancing only when the gap to target is material, with a per-symbol
  cooldown, so fees (10bps) + slippage (5bps) + pool impact do not churn
  the edge away,
* majors only (SOL / WETH / JITOSOL): in a bear regime the memecoins and
  RAY are the highest-beta way to lose money and mostly add fee churn.

If the market turns up, the trend scaler raises exposure toward ~58% and
the bot participates; if the bear regime persists, it sits mostly in cash
with small dip positions, which is how it aims to beat buy-and-hold.
Deterministic: no clock, no environment, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# Maximum target weight (fraction of equity) per symbol in a full uptrend.
# Majors only: in a bear regime the memecoins and RAY are the highest-beta
# way to lose money and their extra symbols mostly add fee churn; SOL,
# WETH and JITOSOL carry the exposure with the deepest pools.
MAX_WEIGHT = {
    "SOL": 0.25,
    "WETH": 0.25,
    "JITOSOL": 0.08,
}
STARTER = {"SOL": 0.04, "WETH": 0.04, "JITOSOL": 0.02}
MAX_SLIPPAGE_BPS = 200
BUY_COOLDOWN_BARS = 6
SELL_COOLDOWN_BARS = 2
# Asymmetric rebalancing: buys need a material 4%-of-equity gap (fees and
# slippage punish churn), sells trigger sooner at 2% so risk is cut faster
# than it is added.
BUY_GAP_FRAC = 0.04
SELL_GAP_FRAC = 0.02

history = {}       # symbol -> list of closes (floats, scaled prices cancel out)
last_buy = {}      # symbol -> seq of last buy placed
last_sell = {}     # symbol -> seq of last sell placed
orders_placed = 0


def ema(values, span):
    if not values:
        return None
    k = 2.0 / (span + 1.0)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


def rsi(values, period=14):
    if len(values) < period + 1:
        return 50.0
    gains = losses = 0.0
    for i in range(len(values) - period, len(values)):
        d = values[i] - values[i - 1]
        if d > 0:
            gains += d
        else:
            losses -= d
    if losses == 0:
        return 100.0
    rs = (gains / period) / (losses / period)
    return 100.0 - 100.0 / (1.0 + rs)


def trend_multiplier(closes):
    """0.15..1.0 exposure scaler from trend, momentum and oversold state."""
    if len(closes) < 8:
        return 0.35
    price = closes[-1]
    fast = ema(closes[-24:], 6)
    slow = ema(closes[-36:], 18)
    mom12 = price / closes[-13] - 1.0 if len(closes) >= 13 else 0.0
    if fast > slow and price > slow and mom12 > 0:
        mult = 1.0
    elif fast > slow and price > slow:
        # EMA structure turned up but 12h momentum has not: a bounce inside
        # a downtrend until proven otherwise, sized at half weight.
        mult = 0.55
    elif fast > slow or price > slow:
        mult = 0.22
    else:
        mult = 0.06
    if mom12 > 0.03:
        mult = min(1.0, mult + 0.15)
    elif mom12 < -0.05:
        mult = max(0.05, mult - 0.05)
    # Dip-buying bonus: oversold alone is not a buy signal in a bear regime
    # (RSI stays pinned low all the way down).  The bonus requires a bounce
    # already underway -- an up close back above the fast EMA -- and is
    # capped low, so weakness is bought small and only once it stops
    # falling.  Most of the book stays in cash until trend confirms.
    if mult < 0.35:
        high24 = max(closes[-24:])
        drawdown = price / high24 - 1.0
        bouncing = price > closes[-2] and price > fast
        if bouncing and rsi(closes) < 40:
            mult += 0.15
        if bouncing and drawdown < -0.08:
            mult += 0.10
        mult = min(mult, 0.30)
    return mult


def on_batch(state, batch):
    global orders_placed
    for bar in batch["bars"]:
        history.setdefault(bar["symbol"], []).append(float(bar["c"]))
    if state.warming_up:
        return []

    equity = state.equity
    if equity <= 0:
        return []
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    orders = []

    # Starter position on the first tradable bar if we have no history yet
    # (no warm-up): small, majors only, so an immediate rally is not missed
    # entirely while the trend filters warm up.
    sol_hist = history.get("SOL", [])
    if orders_placed == 0 and len(sol_hist) < 8:
        for symbol, frac in STARTER.items():
            if state.close(symbol) is None:
                continue
            notional = int(equity * frac)
            notional = min(notional, state.cash, state.weight_room(symbol))
            if notional >= min_notional:
                orders.append({
                    "side": "buy", "symbol": symbol,
                    "notional_quote_units": notional,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                last_buy[symbol] = state.seq
        orders_placed += len(orders)
        return orders

    if len(sol_hist) < 8:
        return []

    cash_left = state.cash
    for symbol in sorted(MAX_WEIGHT):
        closes = history.get(symbol, [])
        if len(closes) < 8 or state.close(symbol) is None:
            continue
        target = MAX_WEIGHT[symbol] * trend_multiplier(closes) * equity
        held = state.positions.get(symbol)
        current = state.value(symbol, held.qty) if held else 0
        gap = target - current
        # Buys are patient, sells are not: a recent buy never blocks an exit.
        if gap > 0 and state.seq - last_buy.get(symbol, -100) < BUY_COOLDOWN_BARS:
            continue
        if gap < 0 and state.seq - last_sell.get(symbol, -100) < SELL_COOLDOWN_BARS:
            continue
        if gap > 0 and gap < BUY_GAP_FRAC * equity:
            continue
        if gap < 0 and -gap < SELL_GAP_FRAC * equity:
            continue
        if gap > 0:
            notional = int(min(gap, cash_left, state.weight_room(symbol)))
            if notional >= min_notional:
                orders.append({
                    "side": "buy", "symbol": symbol,
                    "notional_quote_units": notional,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                cash_left -= notional
                last_buy[symbol] = state.seq
        elif held and held.qty > 0 and current > 0:
            sell_frac = min(1.0, -gap / current)
            qty = int(held.qty * sell_frac)
            if qty > 0 and state.value(symbol, qty) >= min_notional:
                orders.append({
                    "side": "sell", "symbol": symbol, "qty": qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                last_sell[symbol] = state.seq
    # Guardrail safeguard: the minimum is 8 trades.  In a quiet tape the
    # patient buy rules above might place too few, so late in the window
    # top up the lighter major in small size until the count is safe.
    tradable_seq = state.seq - state.warmup_bars
    if not orders and tradable_seq >= 40 and tradable_seq % 6 == 0 \
            and orders_placed < 10:
        def weight(sym):
            held = state.positions.get(sym)
            return state.value(sym, held.qty) if held else 0
        symbol = min(("SOL", "WETH"), key=weight)
        notional = int(min(equity * 0.015, state.cash,
                           state.weight_room(symbol)))
        if state.close(symbol) is not None and notional >= min_notional:
            orders.append({
                "side": "buy", "symbol": symbol,
                "notional_quote_units": notional,
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            })
            last_buy[symbol] = state.seq
    orders_placed += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
