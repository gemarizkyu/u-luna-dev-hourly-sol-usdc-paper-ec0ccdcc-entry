# Dip-Buy Rotation with Momentum Sleeve

![competition](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc.svg)
![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/gemarizkyu/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc-entry/rank.svg)
![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/gemarizkyu/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc-entry/reward.svg)

A deterministic hourly paper-trading bot for the
[make.fun](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
SOL/USDC challenge. Paper money only: it speaks the bars-replay protocol on
stdin/stdout and never touches a network, a wallet, or a real order.

## Strategy

Every three hourly bars the bot looks for sharp 18-bar dips that are
starting to steady without being in longer freefall, and buys up to three
of them at a 24% weight each. Spare slots are filled by a momentum sleeve
(36-bar and 6-bar momentum plus an EMA trend term, volatility-penalised)
only when a name is in a clear uptrend, so a rising window is not watched
from cash. Positions exit on a 4.5% gain, a 6% stop-loss, or after 30 bars;
a 12% portfolio drawdown forces everything to cash. When nothing qualifies,
the bot simply holds cash.

## Run

`python3 main.py` reads hello/batch lines and writes one reply per batch.

<sub>Entered on [make.fun](https://make.fun/r/yyra59b6)</sub>
