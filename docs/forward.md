# Unigent on Windows or Codespaces · SIMULATED

## Start without a broker

On Windows, install [Git](https://git-scm.com/downloads/win) and [uv](https://docs.astral.sh/uv/getting-started/installation/). If Git is already installed, skip the first line.

```powershell
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
```

Reopen PowerShell and choose a short local path outside synced storage. This creates a new directory, preserving other checkouts.

```powershell
cd $HOME
git clone --branch phase-8b-paper --single-branch https://github.com/Harsh-9110/Unigent.git Unigent-8b
cd Unigent-8b
.\online.cmd lab
.\online.cmd stress
```

In an existing Codespace on an older branch with a clean working tree, run these commands once.

```bash
git fetch origin phase-8b-paper
git switch -c phase-8b-paper FETCH_HEAD
bash online.sh lab
bash online.sh stress
```

Use the Windows launcher or replace it with `bash online.sh` in the browser terminal. Both use locked packages and Python 3.12. The laptop only runs commands launched on the laptop. Browser Codespaces uses cloud resources.

## How to read the results

Each method starts with ₹1,00,000 virtual cash per fold. The benchmark buys whole shares at equal budgets using up to 85% of starting cash and holds. The target portfolios rebalance every fifth session with a 30% per-name and 85% aggregate target relative to initial capital. New purchases share 85% of currently available cash, scaled proportionally and rounded down when necessary. Sales do not fund buys at the same decision. These are sizing budgets. Market movements can push actual exposures above them. Orders face existing protections, participation, cash, settlement and daily risk checks. A rejected rotation can leave cash idle until the next signal.

| Method | Signal |
| --- | --- |
| trend | Rank positive 20-session returns with a positive recent five-session return. |
| breakout | Rank closes above the previous 20 closes by breakout size. |
| pullback | Rank five-session losses of 1–6% within a positive 20-session trend. |
| ridge | Fit a regularised linear model to up to 80 adjusted closes per name and rank positive forecasts. |
| optimized | Use the same forecasts and a 20-return covariance estimate with half the off-diagonal covariance removed. Add 1% at a time while expected marginal utility stays positive. |

Ridge uses bounded 1, 5 and 15-session returns and the average absolute daily move over five sessions. The label measures the return from the next close through the sixth subsequent close. Training includes only completed labels, with at least 60 pooled examples. The fixed L2 penalty is 250,000 on the basis-point scale. Risk aversion is 10. Neither overlapping examples nor one chosen basket provide independent evidence of market skill. The delayed run changes execution timing without retraining for that delay.

`lab` uses seed 20261217. Each synthetic path covers 365 calendar days and five fictional names. The first 40% supplies initial history. Four independent flat-start validation windows cover the next 40%. Add daily P&L across windows, without compounding across restarts or assuming liquidation at each boundary. The last fifth stays locked. The lab freezes a validation-only report and offers no final-test or deployment switch. All methods see the same sessions. See [execution assumptions](../configs/simulation.toml) and [rates](../configs/india.toml). Ratios use 252 sessions per year and zero risk-free return.

`stress` repeats the comparison on seeds 82000–82023. Each trial has its own SQLite registry and traces in `artifacts/stress`. The summary retains all outcomes, including losses. Workers are bounded by detected CPUs, 24 tasks and estimated available memory after reserving 1 GiB and allowing 512 MiB per worker. This heuristic cannot guarantee peak memory. One worker is the fallback. Allow at least 1 GiB free disk. No GPU package is required. Worker count never changes seeds or result order.

### Fresh synthetic run after correcting purchase sizing

Counts are out of 24. Net P&L uses 1× proxy costs. The stress column requires positive net and a win over hold at 1×, 2× and 1× with an extra session of delay. Both arms must have fills with no partial orders, rejections or halts in those scenarios. Pending or cancelled orders can still occur. The median rounds down to the paise.

| Method | Positive | Beat hold | Passed stress | Median INR | Worst INR |
| --- | ---: | ---: | ---: | ---: | ---: |
| hold | 9 | — | — | −3,089.69 | −14,289.92 |
| trend | 11 | 10 | 2 | −762.85 | −10,549.18 |
| breakout | 9 | 13 | 0 | −2,220.79 | −7,611.71 |
| pullback | 7 | 14 | 1 | −1,308.44 | −4,991.74 |
| ridge | 4 | 7 | 0 | −3,600.16 | −9,550.34 |
| optimized | 4 | 7 | 0 | −3,513.78 | −10,099.69 |

### Earlier diagnostic run

Commit `6969627` used seeds 81000–81023. The gateway rejected 363 purchases at 1× for insufficient available cash. The original results below are retained so the design change is visible. Changes in performance across the two tables do not isolate the sizing effect because the seeds changed too.

| Method | Positive | Beat hold | Passed stress | Median INR | Worst INR |
| --- | ---: | ---: | ---: | ---: | ---: |
| hold | 11 | — | — | −1,252.13 | −14,547.70 |
| trend | 12 | 15 | 0 | 253.95 | −8,756.07 |
| breakout | 10 | 16 | 3 | −733.77 | −6,850.78 |
| pullback | 12 | 15 | 3 | −66.10 | −10,268.87 |
| ridge | 5 | 9 | 0 | −3,429.26 | −13,324.68 |
| optimized | 7 | 9 | 0 | −2,183.69 | −9,152.31 |

Replaying those same 24 seeds with corrected sizing reduced normal-cost rejections from 363 to zero. Trend passed the stress screen on 5 of those 24 development trials with median net ₹727.81. The fresh batch above had zero normal-cost rejections too, but trend passed only twice, with negative median net. Treat the earlier seeds as development data.

Think of the stress test as a driving simulator. It can expose failures under controlled conditions. Only observations from the actual market can measure how these strategies behave there.

## Private real prices, simulated orders

Use only a private environment where your broker terms allow the intended processing and storage. No email step is built in. Keep the token out of chat, command arguments, source files and screen recordings. Use a fresh token only at the hidden terminal prompt. The [broker authentication guide](https://api-docs.indstocks.com/Users/) distinguishes read access from order permissions. Unigent uses two GET endpoints for prices and identifiers. The token itself may have broader permissions.

1. Run `.\online.cmd check` to validate a small recent response. Only a count is shown. A successful count cannot verify raw adjustment conventions, end-of-day availability or account licensing.
2. For a historical study use the [metadata workflow](online.md) and choose `.\online.cmd lab-data` **first** on an unseen dataset of at least 120 complete sessions over at most 365 calendar days. Confirm prices are raw and corporate actions are complete. The dated example covers October 1, 2024 through December 14, 2026. Keep the original registry. Do not change programs, folders or dates to circumvent a lock. A handpicked current basket introduces selection and survivorship bias.
3. To start observing from today, run `.\online.cmd forward` yourself each trading day after the verified daily bar is final and within two hours of the verified close. The command needs no historical run. Enter the official close in IST, choose five space-separated NSE EQ trading symbols on day one, and verify their ISINs. Independently check the trading calendar and all ex-date events. Add confirmed events in `private/forward/actions.csv` before accepting the session. The file starts with a header only. See [CSV conventions](../README.md). No automatic corporate action source is assumed.
4. Only confirm intervening dates with `CLOSED` if every date was a genuine non-trading day. A missed open session breaks the sequence. Preserve the journal for review. Never relabel a missed day as a holiday or backfill a forward result.
5. Use `.\online.cmd forward-status` offline to reconcile every account. Use `.\online.cmd forward-kill` to permanently stop this journal and cancel pending simulated orders. Holdings remain in the account. There is no automatic reset or liquidation.

SQLite at `private/forward/forward.sqlite3` stores unencrypted validated observations and the latest complete trace. Protect this directory and back it up privately when the process is closed. The journal checks hashes and replays all prior observations under pinned source, settings and fee assumptions before advancing. It detects accidental changes and provides no protection against a malicious local administrator. A failed download commits nothing. A repeated same-day launch shows the saved result. The clock records receipt, not the exact time the broker published the candle. The operator verifies finality.

These six separate accounts start cold. The benchmark can submit on the first close. Rules need 21 sessions, and ridge needs enough completed labels. Idle cash during warm-up affects the comparison. There is no unattended polling. The paper fee scenario holds the December 14 Zerodha example constant for future observations. It is an explicit simulation assumption and can differ from actual INDmoney charges. Compare actual fees, fills, missed signals, custody charges and drawdowns independently. No synthetic trial counts toward the requested three months of forward observation. Reaching three months grants no trading authority.
