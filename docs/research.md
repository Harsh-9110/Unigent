# Research protocol and fee model

## Reproduce the comparison

From the repository root run `make setup`, `make check`, then `make research`. Use `uv run --locked python -m src.data research` on PowerShell. The [validation report](validation.md) records the default example. Both strategies use the same calendar, starting cash, eligible instruments, corporate actions, protection, latency and volume limits. The study never selects the cheapest cost scenario.

**The final test is single-use.** Only when ready to evaluate the frozen model, `make final` consumes the entire last block for one predefined batch of all three costs plus the delay check. Use the same input, store, code revision and configuration as validation. The claim is recorded before simulation, so a failed final evaluation also uses the holdout. Retrieve the saved report for subsequent review. An ordinary research run never consumes it.

## Selection and scoring

1. Split by unique exchange sessions across all instruments. Use the first floor(40% × N) sessions for initial training. Divide the remaining development observations through floor(80% × N) into four non-overlapping validation blocks. Reserve everything later. At least 63 observed sessions are required.
2. At each boundary rank the moving-average windows 2/5, 3/10 and 5/20 on the entire preceding period by 1× net marked P&L. Break ties in the listed order. Truncate at that boundary, ignoring unfilled orders and avoiding future exit labels. Freeze the winner for that fold. Refit on all development sessions to freeze the final choice.
3. Each forward block starts flat with ₹1,00,000 by default. Previous prices warm the signal window for up to 20 sessions. They cannot create positions. On the first visible close, divide 85% of initial capital equally among the instruments present and floor to whole shares. This fixed budget leaves room for price protection and expenses. Both arms use the same starting quantities. The moving-average fixture targets those quantities when the fast average exceeds the slow one, otherwise zero. Buy-and-hold submits once, with any unfilled remainder expiring. Later listings wait until the next block.
4. Re-run the simulator for each arm and cost. The multiplier scales explicit costs before rounding and scales spread and slippage before tick rounding. Zero cost retains tick rounding, capacity, eligibility and settlement restrictions. The 1× model uses 10 bps full spread, 5 bps adverse slippage per side and a one-paisa tick. Maximum participation is 10% of reported volume at the eligible daily close. Partial quantities are charged on actual value. No opening depth or queue position is inferred. Run the same choice at 1× with one extra session of latency. Flag any reversal in the sign of excess P&L.
5. Add each independent block's daily P&L to a single starting equity for the comparison curve. Capital and positions reset between blocks. Positions at each boundary are marked at raw closes. This omits liquidation charges and any cost of moving between portfolios. Treat the result as a comparison of separate validation windows. It cannot be executed as one continuous portfolio without modelling the transitions.

Returns use simple daily changes on the stitched equity path including idle funds. Annual growth uses compounded total growth raised to 252 divided by observed sessions. Volatility and Sharpe use sample standard deviation and square-root-of-252 scaling with a 0% annual risk-free assumption. Short samples are flagged. Sharpe is unavailable at zero variance or fewer than two returns. Drawdown includes the opening balance. Turnover is gross traded value divided by mean daily equity. Trade count counts distinct orders with a fill within each fold. Fills, partial orders, expired shares, pending orders and rejections are recorded separately. Execution drag is measured against raw closes and is already included in the simulated price.

## Estimated NSE equity delivery costs

The [versioned schedule](../configs/india.toml) covers the example of a standard resident individual Zerodha delivery account with the male primary-holder DP tariff. This is a model choice independent of the user's account details. Scope is NSE EQ cash delivery from 1 October 2024 through 14 December 2026, the review cutoff. Missing or overlapping periods fail closed. No subscriptions, borrowing, capital-gains tax or broker order access are involved.

| Line | Model | Reference |
| --- | --- | --- |
| Brokerage | Zero for standard delivery | [Zerodha](https://zerodha.com/z-connect/business-updates/revision-in-exchange-transaction-charges-and-securities-transaction-tax-from-october-1-2024) |
| STT | 0.1% each side, rounded to rupees | [Zerodha STT calculation](https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/how-is-the-securities-transaction-tax-stt-calculated) |
| Exchange and investor protection | ₹297 and ₹10 per crore per side through February 2026. ₹306.99 and ₹0.01 from March 2026 | [NSE FA/73061](https://nsearchives.nseindia.com/content/circulars/FA73061.pdf) |
| SEBI and stamp duty | ₹10 per crore each side. Delivery stamp duty 0.015% on buys | [NSE levies](https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies) |
| Depository participant | ₹13 before GST per instrument per sale day | [DP grouping](https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/what-do-dp-charges-mean) and [historical update](https://zerodha.com/marketintel/bulletin/391488/revision-in-transactions-charges-from-1st-october-2024) |
| GST | 18% on brokerage, exchange, investor protection, SEBI and DP service amounts | [Zerodha charges](https://zerodha.com/charges/) |

The model aggregates by instrument, side and session, rounds STT half up to rupees and other components half up to paise, then posts cumulative differences. GST uses the rounded taxable components. This grouping and rounding are estimates. Verify against a redacted contract note and funds statement before asserting broker parity. See [worked example G](worked_examples.md). Reserve charges using a protected reference price and recheck available cash before each actual debit. A sell with insufficient cash for higher actual fees cancels. Money awaiting settlement cannot finance a trade.

## Audit trail and limits

The default store is `artifacts/datasets`. Under it, `reports/` contains comparison JSON, `runs/` contains content-addressed event logs with per-fill fee lines and metrics, and `experiments.sqlite3` holds the event registry. The `events` table records a parent attempt and each child run, their parameters, code commit, source and lockfile fingerprint, dataset digest, seed, fee digest and outcome. Read it with SQLite using `SELECT id, kind, payload FROM events ORDER BY id`. An attempt with no completion or failure record indicates an interruption. Repetitions and cost scenarios do not inflate the three-candidate count.

The lock is a local research control. SQLite rejects normal row edits and serialises access claims. Replaying the same validation plan must reproduce its digest. Full inspection and ordinary backtests on a registered locked vintage are blocked in that store. Raw files, direct Python calls, earlier use outside the log, changing the store or deleting the registry can bypass this control. A person with filesystem access can inspect the future. Any previously inspected data must be treated as development data. The importer verifies the entire input for quality before simulation. Selection and validation only see historical slices. Supplied membership and delisting history may be incomplete.

## Upgrading a local store

Keep a backup of the complete store before upgrading. The registry now indexes previous exposure and lock records by the ordered validated market, including availability and action terms. Reordering rows or changing line endings cannot unlock the same observations. The recorded bytes, code and plan still pin a replay. If a previous snapshot is missing, restore it. Use the original checkout for a previously frozen plan. A changed observation, truncated series or overlapping sample can have a different identity. The registry cannot establish that related dates are genuinely unseen.

An observation outside freshness limits stops a research evaluation. Halts are counted in metrics. For [Windows five-stock validation](nse_windows.md), an incomplete benchmark, absent strategy fills, halts, rejections or partial orders at 1× trigger an inconclusive warning. Check the actual trade logs before making a comparison.
