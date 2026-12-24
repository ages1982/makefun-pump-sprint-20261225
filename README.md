[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/ages1982/makefun-pump-sprint-20261225/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/ages1982/makefun-pump-sprint-20261225/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)

# Dec 24 Alpha: Selective Flow, Small Stakes, Fast Exits

A deterministic paper-trading bot for make.fun's pumpfun-replay/v2 harness. It reads one `hello` line, then one `batch` per slot, and answers every batch with `orders` for that slot. Paper money only: no wallet, no network, no randomness, no clock.

Small 0.12 SOL stakes, entries only on young coins with broad organic demand (many distinct non-creator buyers, buy flow dominating sell flow overall and recently, creator has not sold, price up 1.5x-3x but not parabolic), and fast mechanical exits: 6% hard stop, 40% take-profit, trailing stop, creator-sell / liquidity-collapse exit, time caps, and a full flatten late in the 6h window. Filters relax in steps only if too few coins have traded, keeping the 20-coin guardrail reachable.

## Run it

```sh
python3 main.py
```
