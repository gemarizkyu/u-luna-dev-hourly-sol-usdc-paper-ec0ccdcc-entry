# Trend-Gated Momentum Rotation

![competition](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc.svg)
![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/gemarizkyu/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc-entry/rank.svg)
![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/gemarizkyu/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc-entry/reward.svg)

A deterministic hourly paper-trading bot for the
[make.fun](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
SOL/USDC challenge. Paper money only: it speaks the bars-replay protocol on
stdin/stdout and never touches a network, a wallet, or a real order.

## Strategy

Every six hourly bars the bot ranks the universe by a blend of 36-bar and
6-bar momentum plus an EMA(8)/EMA(26) trend term, penalised by realised
volatility. It holds the top three names that pass a trend gate, sized by
inverse volatility with a 24% cap per name. Gross exposure steps down when
SOL itself is trending down, positions are cut on a 5.5% stop-loss or
trimmed after an 11% gain, and a 12% portfolio drawdown forces everything
to cash. When nothing passes the gate, the bot simply holds cash.

## Run

`python3 main.py` reads hello/batch lines and writes one reply per batch.

<sub>Entered on [make.fun](https://make.fun/r/yyra59b6)</sub>
