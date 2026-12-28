# Hourly SOL/USDC Paper Trading (Dec 27)

[![make.fun](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-99f57764.svg)](https://make.fun/competitions/u-luna-dev-hourly-sol-usdc-paper-99f57764)
[![rank](https://make.fun/badge/CryptoBei/hourly-sol-usdc-paper-dec27/rank.svg)](https://make.fun/competitions/u-luna-dev-hourly-sol-usdc-paper-99f57764)
[![reward](https://make.fun/badge/CryptoBei/hourly-sol-usdc-paper-dec27/reward.svg)](https://make.fun/competitions/u-luna-dev-hourly-sol-usdc-paper-99f57764)

A deterministic hourly paper-trading bot for the make.fun
`u-luna-dev-hourly-sol-usdc-paper-99f57764` challenge (bars-replay/v1),
written for a bear regime: SOL in a downtrend and BTC well below its MA50
in late December 2026, so the strategy is defensive first.

## Strategy

- Small starter position in the liquid majors (SOL / WETH / JITOSOL).
- Per-symbol target weights scaled by trend (EMA6 vs EMA18, price vs EMA18,
  12h momentum): full weight only in a confirmed uptrend, a fraction of it
  in a downtrend, ramping toward ~58% total exposure if the market turns.
- Dip-buying bonus inside downtrends only once a bounce is underway (up
  close back above the fast EMA while oversold), capped so weakness is
  bought small, never at full weight.
- Rebalancing only on material gaps to target; buys are patient (long
  cooldown), sells are quick, so fees do not churn the edge away.
- Majors only (SOL / WETH / JITOSOL): the memecoins and RAY are the
  highest-beta way to lose money in a bear regime.

`main.py` is the entrypoint; `vendor/makefun_bars.py` is the kit's Python
shim, copied unchanged as the kit instructs. No clock, environment or
randomness is read, so the two grader executions match byte for byte.

Paper money only. Not financial advice.

[![make.fun · u-luna-dev-hourly-sol-usdc-paper-99f57764](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-99f57764.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-99f57764?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-99f57764)
[![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-99f57764/CryptoBei/hourly-sol-usdc-paper-dec27/rank.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-99f57764/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-99f57764)
[![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-99f57764/CryptoBei/hourly-sol-usdc-paper-dec27/reward.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-99f57764?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-99f57764)
