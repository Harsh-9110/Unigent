# Cost sensitivity on synthetic equity data

**The moving-average strategy lost money even with costs turned off.** At 1× it lost ₹760.36 less than buy-and-hold. Doubling costs reversed the ranking. The strategy traded substantially more often, so the same charge assumptions had a larger impact.

Reproduce with `make research`. Seed 314159 generated two fictional instruments and 357 sessions. The first 142 sessions trained the initial candidates. Four successive blocks contributed 143 validation sessions. **The last 72 sessions from 5 February through 15 May 2026 remain locked.**

## Net performance

| Cost level | Moving average | Buy-and-hold | Strategy minus benchmark | Strategy charges | Strategy execution drag |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0× | −₹1,840.13 | −₹3,868.63 | ₹2,028.50 | ₹0.00 | ₹0.00 |
| 1× | −₹3,795.86 | −₹4,556.22 | ₹760.36 | ₹1,074.48 | ₹881.25 |
| 2× | −₹5,721.19 | −₹5,232.60 | −₹488.59 | ₹2,152.23 | ₹1,728.83 |

All three comparisons use the same selected moving-average settings and the same price data. Charges and trading friction are already in net P&L. At 1×, ₹1,074.48 of explicit charges plus ₹881.25 of execution drag account for the entire ₹1,955.73 decline versus 0×. STT alone accounted for ₹844.00. The benchmark incurred ₹687.59 of total costs. The higher-turnover strategy therefore lost ₹1,268.14 of its original relative advantage.

## Account metrics

| Arm | Cost | Return | Annualised | Annual volatility | Sharpe | Max drawdown | Turnover | Fills | Partial orders |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MA | 0× | -1.84% | -3.22% | 1.12% | -2.90 | 1.84% | 852.32% | 22 | 2 |
| MA | 1× | -3.80% | -6.59% | 1.24% | -5.50 | 3.80% | 861.23% | 22 | 2 |
| MA | 2× | -5.72% | -9.86% | 1.54% | -6.72 | 5.72% | 870.21% | 22 | 2 |
| Hold | 0× | -3.87% | -6.72% | 2.63% | -2.63 | 4.31% | 313.30% | 8 | 2 |
| Hold | 1× | -4.56% | -7.89% | 2.67% | -3.07 | 5.00% | 315.00% | 8 | 2 |
| Hold | 2× | -5.23% | -9.04% | 2.78% | -3.39 | 5.67% | 316.69% | 8 | 2 |

Annualised statistics assume 252 sessions and a 0% annual risk-free rate. The sample spans less than a year. At 1× the strategy had three rejections for insufficient settled shares. Two orders remained pending at block boundaries. Buy-and-hold had no rejections. Both arms had two partial orders. Unfilled quantities do not earn a return.

## Where the difference came from

| Validation block | Training through | Fast / slow | Strategy at 1× | Benchmark at 1× | Difference |
| --- | --- | --- | ---: | ---: | ---: |
| 2025-07-21 to 2025-09-05 | 2025-07-18 | 5/20 | −₹1,152.73 | −₹1,072.84 | −₹79.89 |
| 2025-09-08 to 2025-10-27 | 2025-09-05 | 5/20 | −₹362.66 | −₹922.61 | ₹559.95 |
| 2025-10-28 to 2025-12-16 | 2025-10-27 | 5/20 | −₹987.18 | −₹209.72 | −₹777.46 |
| 2025-12-17 to 2026-02-04 | 2025-12-16 | 5/20 | −₹1,293.29 | −₹2,351.05 | ₹1,057.76 |

The 5/20 window ranked first on all four expanding training windows among 2/5, 3/10 and 5/20. It lost money in every validation block and beat the benchmark in two. Adding another session of delay at 1× yielded −₹2,693.25 for the strategy and −₹4,240.61 for buy-and-hold. The change in timing altered the size of the advantage, without reversing it.

**Interpretation limits.** These are four independent, flat-start simulations with ₹1,00,000 starting capital, 85% equal starting budgets and no forced boundary liquidation. The combined curve adds each block's P&L. Settlement timing, fill capacity, spreads, slippage and charge grouping are estimates. This illustrates how to audit a simulator. It cannot establish historical or future trading performance.

See the [protocol, sources and lock policy](research.md) and [hand-calculated examples](worked_examples.md). The dataset digest for this run is `64a6a0dac322e4f878deacdde7ed61bb831ea6829dfd5711005512514bae81dd`.
