# Project progress

## 14 December 2026 · Design review

Read the full repository instructions and specification at `9765d27` and the five-page blueprint. Drafted [the architecture, contracts, ledger checks and 25 proposed tests](design.md). The owner subsequently delegated the [five design choices](decisions.md).

**Available now** — A paper design, a hand-calculated ledger example and the mapping from each release requirement to planned tests. Open `docs/design.md` in a Markdown viewer.

**Unavailable** — No application, data pipeline, executable tests, verified fee schedule or performance result exists. The repository contains no Makefile. Running `make check` exits with code 2.

```text
make: *** No rule to make target 'check'.  Stop.
```

**Next step** — Wait for the owner's Phase 1 prompt. When implementation is authorised, record independent worked examples and write failing accounting, fill and risk tests before implementing those behaviours.

**Analogy** — A pending card purchase reduces what you can spend. The hold becomes a real charge only when the purchase goes through. Counting the hold and the charge as two expenses would understate your balance. Order reservations work the same way.

## 14 December 2026 · Defaults selected

Recorded the five delegated decisions. Added T26 for execution timing sensitivity, bringing the plan to 26 tests. Checked the official NSE report format and Zerodha's published fee categories. No historical dataset was imported and no broker charges were implemented. Phase 1 has not started.

## Phase 1 · Daily data foundation

Implemented the Python 3.12 skeleton, uv lock, Make targets, CI workflow, CSV validation, dated instrument mappings, synthetic generation, point-in-time adjustments and verified Parquet snapshots. The CLI can inspect a dataset or show adjusted closes at a cutoff. The eight intentionally broken files each have an independent rejection assertion. The 26 design-level release cases span future phases and remain distinct from today's data tests.

Run `make setup`, `make check`, `make ingest` and `make dev`. See [the walkthrough](../README.md) for private file contracts. The synthetic fixture exercises 142 bars and three corporate actions. No broker data, credentials, paid subscriptions, actual returns, portfolio ledger, API or UI are included. The optional PostgreSQL profile is unused. The simulator is deferred and `make backtest` exits explicitly after checking data.

Think of the manifest as a seal on a parcel. If a file changes after packing, verification detects that the contents no longer match the seal.

## Phase 2 · Simulated execution

Wrote [six hand-calculated trades](worked_examples.md), committed failing tests, then added the queue, strategy views, exchange, order transitions, reservations, FIFO inventory and balanced journal. The backtest command now runs both fixtures. Release checks 1, 2, 3 and 6 have executable coverage. The tests and assumptions are described in the [README](../README.md).

Run `make setup`, `make check`, `make backtest` and `make backtest STRATEGY=hold`. Seed 42 on the default artificial market produced net changes of −6,440 paise for the moving-average fixture and −4,740 paise for buy-and-hold. The former finished with one open order. These numbers test accounting only.

The trace records the final state and completed postings. It cannot yet restart a paper session after a crash. Settlement timing and charges remain synthetic. Like an outstanding cheque, a receivable can contribute to the account's value before it becomes spendable.

## Phase 3 · Walk-forward evaluation

Implemented dated, itemised charges, volume-constrained repricing, independent walk-forward folds, a one-shot test claim, experiment records, full account metrics and benchmark comparisons. Run `make research` to reproduce [the validation results](validation.md). No real market observations or capital were used. The final test remains locked. Think of the last block as a sealed exam paper. Reviewing it before choosing the strategy would invalidate the exam.

The rates are sourced, although exact statement reconciliation, separate settlement calendars and terminal liquidation costs remain outside the example.

## Phase 4 · Risk and paper recovery

Implemented account limits, kill, disconnect, clock controls, daily replay, transactional storage and restart. Release test 5 now covers stale or duplicate frames, lost connectivity, process death between a fill and its postings, and recovery from committed events. Additional checks cover corrupt rows, competing writers and loss limits during outages.

Run `make paper COUNT=12`, `make paper` and `make paper ACTION=reconcile`. The [paper guide](paper.md) records the identical final hashes of resumed and uninterrupted simulations. Think of a transfer between two bank accounts. The debit and credit must survive together or both disappear. A simulated fill and its ledger postings follow the same rule.

The replay uses a recorded clock. There is no live feed, broker connection, web control panel or independent broker statement reconciliation.

## Phase 5 · SIMULATED dashboard

Added the [dashboard and API](dashboard.md). Run `make setup` and `make dev` locally. Build the read-only example with `make demo`. Browser tests cover a real backtest, comparison, risk rejection, positions, paper halt across two tabs, mobile navigation and offline use. The dashboard acts like a bank statement viewer. It displays the ledger's records and keeps each simulation separate. There is no live brokerage integration, public API or hosted deployment.

## Phase 6 · Synthetic limit order book

Built Python first, then C++20. Five benchmark streams produced 157,209 identical trades from 500,000 commands. Run `make verify-lob` for parity or `make bench-lob` for parity and timings. The [method and worked example](order_book.md) cover priority, partial fills, price changes, measurement and limitations.

Imagine a queue of sellers at each price. A buyer visits the lowest eligible price first. At that price the earliest seller goes first. A seller requesting a larger place in the queue must rejoin at the back. These synthetic queues do not represent the historical exchange book.

## Phase 7 · Public demo

Added the read-only factory, guarded export, offline browser checks, full-history scan and [release guide](release.md). Published the synthetic HTML on a static host. The dashboard uses [demo.unigent.me](https://demo.unigent.me) so the original homepage can remain at [unigent.me](https://unigent.me). See the [three-minute script](demo_script.md) for the order-to-fill example and benchmark.

The public page works like a printed account statement with interactive charts. Readers can inspect a past trade without having the keys to the account. Run `make demo` for the file or `DEMO_MODE=1 make dev` for a loopback preview.

## Phase 7.1 · audit repairs and private five-stock workflow

Reproduced 15 failures in the initial regression set. Added lock migration, rollback, lost-response, replay, exact arithmetic, stale-data and five-stock ingestion checks. All 20 original independent audit probes passed after repairs. Local `make check` passed 197 tests with a Starlette test-client deprecation warning. The five-name fixture uses 355 fictional bars. It verifies the research registry contains a frozen validation selection and no full exposure or final claim. The default synthetic cost comparison still matches [validation.md](validation.md).

Use [the Windows instructions](nse_windows.md) with permitted local exports. No real five-stock run, live market feed, broker orders or production deployment are part of this change.

## Phase 8A · browser terminal and daily market data

The [online launcher](online.md) replays a synthetic paper account and runs an independent locked study. The seed-42 replay reconciled 19 fills across 71 sessions and closed at ₹99,767.88 on ₹1,00,000 starting capital. Local `make check` passed 219 tests with one test-client deprecation warning. The 22 new tests include repeat runs, credential and endpoint restrictions, incomplete responses and a fictional five-stock request through locked validation. No live broker token was used. Real account connectivity, cloud data rights, price adjustments and forward paper performance remain unverified.

## Phase 8B · synthetic comparisons and private daily paper tracking

Added five strategy variants, pooled ridge, constrained risk allocation, 24-seed CPU stress runs and a Windows launcher. The [guide](forward.md) gives commands, methodology, results and limits. The fixed synthetic run used nine cloud workers. Breakout and pullback each passed the cost and execution screen in three out of 24 markets. No candidate has demonstrated reliable profitability.

Private forward tracking accepts a newly completed day and reconciles six simulated accounts. Tests cover a fictional master and candles, secret handling, duplicates, missed and stale observations, crash rollback, action revisions, restart, journal corruption and permanent stop. The public site is unchanged. No real account authenticated. Real data permission, corporate action completeness, publication timing, account-specific costs and forward results remain unverified.

Local Linux `make check` passed 231 tests with one Starlette test client deprecation warning. Formatting, lint, static type checks and dashboard checks passed. Re-run `bash online.sh lab` or `.\online.cmd stress` without credentials. New Windows CI steps exercise both launchers' underlying workflows using synthetic data.

### Cash sizing follow-up

The first Windows and Linux CI jobs passed on `6969627`. The cash-aware regression test failed on the original sizing. After the change, `make check` passed 232 tests with the same warning. Replaying the original 24 markets at normal costs reduced cash rejections from 363 to zero. The new default seeds 82000–82023 also produced zero rejections at normal costs. Every strategy had negative median net P&L in that fresh batch. No winner selected.
