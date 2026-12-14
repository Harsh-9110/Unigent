# Unigent · Design for a daily cash-equity simulator

**Status** — Design defaults selected on 14 December 2026. See [the decision record](decisions.md). No engine, test result or investment performance is claimed here. Based on [AGENTS.md](../AGENTS.md) and [SPEC.md](../SPEC.md) at `9765d27`, plus the supplied *Quant Trading Build Blueprint*, pp. 1–5. Repository rules govern where the blueprint offers alternatives.

**Run defaults** — Start with ₹1,00,000 (10,000,000 paise) of simulated capital, configurable per run. Keep tiny hand-calculated test balances independent of this setting. Use seeded synthetic inputs first. For private historical research, target permitted NSE CM-UDiFF Common Bhavcopy Final CSVs from manually downloaded archives. Verify headers by version, retain the original archive hash and the extracted file hash, and reject unknown formats. Keep corporate actions, calendar, settlement and universe membership as separate dated inputs.

**First proof** — Run one seeded, synthetic, two-instrument scenario offline. Show the exact information behind a decision, one rejected order, one partial fill, the resulting balance and the same final digest after a crash. A reader should be able to reproduce the arithmetic in [§5](#5-ledger-and-reconciliation) with a calculator.

**Boundary** — One user, one INR account per run, NSE cash equities, whole shares, long only, no borrowing. Daily historical simulation and incremental paper simulation use the same matching rules. No broker client, credentials, order endpoint or live-mode switch. Live execution requires a separate, explicit Phase 8 decision. No paid services or new dependencies are needed for this design.

**Reading guide** — Start with the [spec review](#8-review-of-specmd) for decisions, [timing model](#2-time-data-and-matching) for fill assumptions, [event contract](#3-event-contract-and-deterministic-processing) and [orders](#4-orders-and-risk) for implementation boundaries, or the [test matrix](#7-failure-modes-and-tests-that-catch-them) for evidence required before release.

## 1. Architecture and ownership

One Python 3.12 process owns each run. A single writer serialises every decision for that account. Different symbols compete for the same cash. Letting independent symbol workers spend it is an accounting bug. Process a session at a time, retaining just the history window and state needed for the next decision.

```mermaid
flowchart TD
    A["Private CSV or seeded fixture"] --> B["Validate and freeze inputs"]
    B --> C["Simulation clock and queue"]
    C --> D["As-of strategy view"]
    D --> E["Target to order intent"]
    E --> F{"Risk and reservation"}
    F -->|deny| G["Reason and audit record"]
    F -->|allow| H["Simulated exchange"]
    C -->|eligible session| H
    H --> I["Fill, fees and ledger"]
    I -->|positions and available cash| F
    I --> J["Committed journal"]
    G --> J
    J --> K["Metrics and read models"]
    K --> L["Local API and dashboard"]
    J -->|recover| C
```

The diagram shows information flow. The journal also records input, strategy, control and order events. One transaction commits a cause and all its immediate effects before observers see any of them. The exchange accepts only a risk-approved, reserved order. It cannot read strategy code or mutate balances.

| Owner | Owns | Boundary |
| --- | --- | --- |
| `src/data` | Manual CSV ingestion, synthetic generation, calendar, instrument history, actions, manifest, Parquet snapshots | Supplies a time-ordered stream. No order or account logic. |
| `src/events` | Versioned immutable contracts, units, canonical encoding, validation | Depends on no API, strategy, database or wall clock. |
| `src/backtest` | Clock, queue, run state, session barrier, target conversion, orchestration, experiment registry and reports | Calls pure domain policies through explicit interfaces. Never imports API or web code. |
| `src/strategy` | Buy-and-hold and moving-average fixtures | Reads immutable as-of windows and portfolio snapshots. Returns target shares only. No raw file handles, network, database, orders or later rows. Trusted local strategies only. |
| `src/risk` | Limits, freshness, halt state, reason codes and reservation requests | Reads committed state plus this batch's staged changes. Missing input means deny. Cannot submit orders. |
| `src/execution` | Order transitions, capacity allocation and simulated price, fee policy and fill proposals | Cannot bypass approval, persist balances or call a broker. |
| `src/portfolio` | Reservations, FIFO lots, cash buckets, entitlements, postings, marks and independent reconciliation | Sole authority for balances. Does not choose trades. |
| Persistence adapters under `src/backtest` | Append, recover and project via a narrow journal interface | Keep SQLAlchemy/PostgreSQL outside domain modules. Projections and snapshots are disposable. |
| `src/api` and `web/` | FastAPI commands, REST snapshots, WebSocket updates, React/TypeScript/Vite views | Commands enter the queue. Clients never calculate authoritative P&L, edit the log or call execution. |

**Storage and cost.** Keep originals private and immutable. Use Polars for validation, partitioned Parquet for normalised bars and DuckDB for bounded scans. A run pins content hashes, never “latest”. Use a lightweight local journal for the first offline fixture. For durable multi-table commits use the specified PostgreSQL in local Compose, with one writer lock per run. Store event batches, run manifests, deduplication keys, experiment attempts and rebuildable projections. Keep large datasets out of PostgreSQL. Bound queue prefetch, page history and measure peak memory on the target laptop before adding services. No cluster or hosted database.

**Modes.** Historical backtests consume a sealed manifest. Paper mode accepts a new completed session once, logging arrival, timeout and operator events from an outer adapter. No progress inferred from silence. Input replay feeds those recorded inputs into the same engine. Recovery instead applies committed facts without calling the strategy, matcher or random generator again. No mode may see an incomplete session as complete.

**Delivery.** Local API and database bind only to loopback. Restrict origins and hosts, protect write commands with a local session token and require idempotency keys. A reconnect fetches a snapshot at sequence N then consumes N+1 onwards, refetching on gaps. Provide run comparison, equity, drawdown, positions, orders, fills, rejection reasons and kill status with loading, empty and error states. Public `DEMO_MODE` is a separate static build from an allowlist of synthetic exports. No API address, command controls, private data, secrets, broker modules or fallback to localhost. No remote access in this phase.

## 2. Time, data and matching

### What a strategy can know

- Record raw SHA-256 per file and hashes for normalised content, schema, importer, calendar, universe history and corporate actions. Pin source, permission status, revision, time coverage and missing-session report. Do not scrape or commit private inputs.
- Resolve a dated symbol and series to a stable instrument ID. Validate one bar per instrument and session, positive raw prices, low ≤ open and close ≤ high, nonnegative integral volume, effective trading units and calendar membership. Quarantine conflicting rows, unresolved renames and unexplained jumps above a recorded threshold. Never silently forward-fill a tradable price.
- A session date is an Asia/Kolkata exchange label. Derive aware UTC instants from the versioned calendar, including exceptional sessions. A bar's effective close and the time it became knowable can differ. A date-only CSV needs an explicit assumed publication delay, recorded in the report. Unknown availability blocks claims about historical timeliness.
- At time T expose only facts with `available_at ≤ T`. Use a complete, consistently ordered cross-section before generating any target. A late revision starts a new data vintage. Never rewrite a past decision. Features fit only past data. Warm-up may use earlier observations, never later observations.
- Apply split, bonus and dividend adjustments to signal history **as known and effective at T**. Never use a final fully back-adjusted file for all earlier decisions. Preserve raw prices for fills and marks. Adjust the ledger separately as described in §5.

### Default daily execution model

A signal after session D closes can place an order for the **next eligible session's close proxy**. This deliberately trades a full session later. A daily bar cannot reveal the opening queue, spread, available depth or path between high and low. A close proxy is a simulation assumption and does not guarantee that price was executable.

1. At D's decision cutoff, create targets in stable instrument order. Convert a target to a delta against held shares plus outstanding buys minus outstanding sells. Skip zero deltas. Allow one active order per instrument for the first slice. Cancel and release before replacing.
2. Determine the first scheduled session strictly after D whose submission cutoff has not passed after the configured delay. Latency is measured in whole sessions for v1. Persist the eligible session at submission. Never search the future for a convenient price. An unexpected missing required bar halts the run. A known non-trading day is skipped by the calendar.
3. Approve and reserve at D. For the eligible session, process halts, settlement postings and effective actions first. Buffer the completed bar batch privately. Before matching, verify data freshness, eligibility, risk state, valid units, fee coverage and reservations. Previously approved quantities cannot increase based on that day's prices.
4. Model a raw close reference with adverse half-spread plus slippage. For total adverse fraction a, buys use close × (1 + a) rounded up to a valid tick, sells use close × (1 − a) rounded down. Require a positive valid price within the precommitted protection bound. Otherwise cancel with a reason. Disclose any model price outside the observed range. Never infer a path or pick a favourable high or low.
5. Per instrument and session, the shared capacity is floor(participation × reported volume), rounded down to whole lots. Allocate in acceptance sequence, then client ID. Both sides consume the same pool. This is an **ex-post daily participation proxy** for an already committed order. Zero volume gives zero fills. No use of D+1 volume for a D decision or a D+1 opening fill. Cancel the unfilled remainder after that session.
6. Post fills and fees, release unused holds, mark raw closes, then evaluate the daily loss limit before exposing the next strategy view. A close-time stop cannot undo a fill or prevent an intraday loss. No forced liquidation at the dataset boundary. Report open positions at the last valid mark and pending orders separately. Do not manufacture a final fill or cancellation because a file ends.

An optional next-open model would need a separate opening observation and capacity estimated solely from previously available information. It must not reuse the completed session's high, low, close or volume.

## 3. Event contract and deterministic processing

The following are data definitions, not application code. All fields are required unless marked optional. Monetary amounts are integer paise, carried as base-10 strings across JSON boundaries. Use fixed-context Decimal for ratios, intermediate products and adjustments. Store timestamps as UTC ISO 8601 with six fractional digits and Z. Reject naive datetimes, invalid prices, floating-point money and unknown schema versions.

| Envelope field | Type and meaning |
| --- | --- |
| `v`, `kind` | Positive schema version and closed event name selecting the payload below. |
| `run_id`, `event_id` | Stable logical run key and unique event key within it. An operational attempt ID lives outside the canonical stream. |
| `source`, `source_seq` | Named producer and persistent unsigned sequence. Retries preserve both. |
| `effective_at`, `available_at`, `session` | Economic instant, earliest knowledge instant and exchange date. Announcements may describe future actions. Execution waits for both availability and effectiveness. |
| `sim_at`, `phase`, `seq` | UTC dispatch time ≥ availability, fixed phase and gap-free committed sequence starting at 1. Assign seq on commit, never as the queue tie-breaker. |
| `instrument_id`, `cause_id`, `client_order_id` | Nullable stable instrument, parent event and order references. Required where applicable. A fill must refer to a prior approval and order. |
| `payload`, `payload_hash` | Typed body and SHA-256 of canonical immutable content. Verify the envelope as well as payload on duplicate delivery. |

| Kind | Required payload |
| --- | --- |
| `Clock`, `Control` | Session boundary or timeout, or command ID, action (halt, kill, reset, cancel), actor and reason. |
| `Bar`, `SessionReady` | Raw open/high/low/close paise, volume shares, source revision and quality flag per bar. Barrier carries session slice hash and expected/received instrument sets. |
| `Action`, `Settlement` | Unique action or obligation ID, type, entitlement basis, effective and due times, ratio or amount, source, affected lots and posting references as applicable. |
| `Signal` | Strategy and parameter versions, as-of cutoff, feature-window digest, target whole shares, reason. |
| `OrderRequested`, `RiskDecision` | Immutable request from §4. Decision records allow/deny, ordered reasons, policy version, observed values, limits and holds. |
| `OrderChanged` | Prior and next state, order revision, cumulative filled shares, cancelled shares, active remainder and reason. |
| `Fill` | Unique fill ID, order ID, side, incremental shares, reference and execution paise per share, spread/slippage inputs, notional, session, capacity consumed and model version. |
| `FeePosted`, `LedgerPosted` | Posting ID, source event, component, grouping key, rule version, signed balance changes, lot and obligation references. A correction references the original posting. |
| `Mark`, `Halt` | Raw mark and its time, valuation quality and account totals, or halt reason, triggering event and reset requirements. |
| `Checkpoint` | Last applied input cursor, virtual time, pending event references, strategy and generator state, state digest and prior batch digest. Commit the batch digest separately to avoid a self-referential hash. |

**Queue order.** Sort by (sim_at, phase, instrument ID or empty, fixed source rank, source_seq, event_id). At a common instant use these phases in order.

1. Kill, timeout, halt and explicit cancel commands.
2. Due settlements and effective corporate actions, with action-specific entitlement snapshots.
3. Raw bars, quality checks and the session barrier.
4. Eligible old orders, fill allocation, fee postings, remainder cancellations and reconciliation.
5. Marks, daily risk checks and strategy snapshots.
6. Signals, new requests, atomic risk decisions and acknowledgements for later sessions.
7. Committed projections and metrics.

Within a phase process a parent and its immediate consequences as one ordered batch. For example, a fill changes the order and ledger before the next allocation. Never insert a child ahead of its cause. A command received during a commit takes the next legal boundary. Do not backdate a kill. Log its effective sequence.

**Identity and replay.** Derive input IDs from stable source identity and revision. Derive child IDs from parent, kind and deterministic ordinal. Never seed IDs or random draws from future data, wall time or the full dataset hash. Compare immutable input content before changing state. Same key and identical content returns the recorded outcome, including for a rejected request. Same key with different content raises an integrity halt. Deduplicate fills and postings by economic ID even under a fresh delivery ID.

**Commit and restart.** Append facts, sequence checkpoint, cumulative digest, input cursor, deduplication keys and projection changes atomically. On restart verify schema, contiguous sequence, digest against the committed checkpoint and pinned inputs. Restore a verified snapshot or replay from genesis. Restore pending work, holds, fee groups, virtual time, risk latches, strategy state and seeded generator state from committed state records. Compare reconstructed orders, obligations and ledger to the last committed totals before accepting another event. Mismatch means read-only halt. An uncommitted batch is retried once through normal deduplication.

**Reproducibility.** Pin commit and clean tree, lockfile/runtime, decimal precision and rounding, seed and generator algorithm, all input hashes, policies, scenario, benchmark and ordered external commands. Use stable sorting and deterministic reductions. Hash canonical UTF-8 JSON lines with sorted keys, fixed money and decimal scales, LF endings and no volatile paths, request IDs, host names or elapsed times. Compare event, ledger and report digests separately. Identical reruns include the same logical run ID. For future-data mutation tests compare the economic prefix, excluding run provenance and end-of-file summaries.

## 4. Orders and risk

| Order field | Contract |
| --- | --- |
| `run_id`, `account_id`, `client_order_id` | Unique composite key. Generated deterministically from the signal and intent ordinal. Preserve on retry. |
| `signal_id`, `strategy_id`, `instrument_id` | Stable references. Symbol is display metadata only. |
| `side`, `qty`, `lot_size` | BUY or SELL, positive whole shares divisible by the effective lot size, positive lot size. |
| `style`, `protection_paise`, `tif` | Simulated next-close order with a predeclared maximum buy or minimum sell price. Valid for one eligible session. No intraday limit-order matching. |
| `submitted_at`, `eligible_session`, `expiry_session` | UTC decision instant and exchange dates fixed when submitted. No same-session eligibility. |
| `state`, `revision`, `accepted_seq` | Derived status, increasing integer revision and nullable acknowledgement sequence. |
| `filled_qty`, `cancelled_qty`, `leaves_qty`, `rejected_qty` | Derived cumulative filled, withdrawn, still-active and rejected shares. Rejected orders have zero active or filled shares. |
| `filled_notional_paise`, `hold_cash_paise`, `hold_qty` | Sum of fill notionals and remaining reservations. Derive average fill price from totals without rounding it back into cash. |
| `policy_id`, `reason` | Versioned policy set and nullable machine-readable reason. Required on denial or cancellation. |

| From | Allowed next states | Effect |
| --- | --- | --- |
| NEW | ACK, REJECTED, CANCELLED | Risk denial records REJECTED without routing. ACK requires an atomic hold. A kill can withdraw a pending request. |
| ACK | PARTIAL, FILLED, CANCELLED | Positive fill consumes a hold. Expiry or failure of a later check cancels the outstanding quantity. |
| PARTIAL | PARTIAL, FILLED, CANCELLED | Each new fill is strictly positive and at most the outstanding quantity. Cancellation preserves all prior postings. |
| FILLED, CANCELLED, REJECTED | None | Identical retries are recognised before transition checks. Any new transition is an error. |

For every order, requested = filled + active + cancelled + rejected. FILLED means cumulative filled equals requested. No rejection after a partial fill. An invalid transition aborts the batch and records an integrity fault. Never quietly discard an unexpected fill.

**Pre-trade gate.** Evaluate in a fixed order and record reason codes even when the caller disconnects. Resolve exact retries before counting new requests. Check run status and completeness, positive quantity and tick/lot validity, fresh session data, daily loss, rate limit, maximum order notional, projected gross long position including open buys, available shares for sells and available cash including fees. Pending sells do not create buying power. A missing policy, mark, calendar or applicable charge rule fails closed.

- Reserve buy quantity × protection price plus a conservative upper bound on all incremental charges. Reserve settled sale shares and the full fee allowance for sells because sale proceeds are unavailable until settlement. Holds are allocated in deterministic order. If the fee bound is unknown, deny. Recheck against actual price, gross notional limits, remaining reservations and fees before posting. Do not silently trim an unaffordable order into a profitable one.
- Freshness is measured against expected complete sessions and declared publication deadlines. A weekend is different from a missing expected file. An external paper watchdog emits recorded timeout events. A stale feed halts matching and new approvals, cancels resting orders and flags valuations. A later bar alone cannot clear a halt.
- Count unique attempts per account in the virtual interval (T − 1 second, T], including simultaneous requests. Never throttle cancels or a kill. This is a simulated burst control. It makes no claim about an exchange rate limit.
- Daily loss is previous valid end-of-day equity minus current marked equity, including fees and entitlements. Start day one from opening cash. At or above a configured positive limit, latch a halt and cancel remaining orders. Reopening requires a logged reset, fresh data, reconciliation and a cleared breach. If valuation is unknown, halt immediately. This cannot cap gap losses.
- Persist a kill before further matching. Atomically block submissions, cancel open quantities and free unused holds. Preserve holdings, prior fills and settlement obligations. A repeated kill is harmless. Recovery starts halted if the last committed state was halted.

## 5. Ledger and reconciliation

Use a journal of immutable, balanced entries. Debit and credit totals must agree **per posting**. Cash, receivables, inventory at cost, expenses, income and opening capital are separate accounts. Keep holds in a separate reservation register. Mark-to-market gains stay in valuation views. Assume no deposits, withdrawals, interest or tax on investment income in a run.

| Event | Debit | Credit |
| --- | --- | --- |
| Initial funding | Settled cash | Opening capital |
| Buy | Inventory at gross cost | Settled cash |
| Sell | Sale receivable and any realised loss | Inventory at disposed basis and any realised gain |
| Charge | Fee expense | Settled cash |
| Dividend entitlement | Dividend receivable | Dividend income |
| Cash received | Settled cash | Corresponding receivable |

**Default delivery model.** Debit purchases immediately from available settled funds and add economic shares to unsettled lots. A sale removes settled shares and records proceeds receivable. Release sale cash and bought shares only on a recorded settlement event. For the first supported normal delivery series use the pinned settlement schedule with its own holidays. Exclude optional same-day settlement, failed delivery and unsupported series. Treating all buys as immediately sellable or all proceeds as spendable would overstate capacity. This conservative model does not promise broker buying-power parity.

**After every fill, fee, action, settlement and mark**, recompute the following from independent journal totals. All money equalities must hold to the paise. A mismatch rolls back the batch, halts processing and records the offending IDs.

| Invariant | Independent check |
| --- | --- |
| Shares | Economic shares = settled + unsettled = sum of open lot quantities = buys − sells + action deltas. Settled − reserved sales ≥ 0. No lot is negative. |
| Funds | Settled cash − cash holds ≥ 0. Receivables cannot fund orders. Cash and share holds equal the sum for remaining active orders. A terminal order has no hold. |
| Conservation | Let C be settled cash plus sale and dividend receivables, E₀ starting cash, B buy notionals, S sale notionals, D dividend income recognised once and F all posted fees. Then C = E₀ − B + S + D − F. Settlement only reclassifies balances. |
| Basis | Gross FIFO basis K of open lots plus all disposed basis equals B, absent other basis-changing actions. Allocate partial-lot paise deterministically and give the last share the exact residual. Fees are expensed once, outside K. |
| Performance | M = sum of economic shares × raw mark. Equity = C + M. Gross realised R = S − disposed basis. Unrealised U = M − K. **Equity − E₀ = R + U + D − F.** Holds do not reduce equity. |
| Fill integrity | Notional = incremental shares × execution price. Sum of distinct fills agrees with order quantity, notional, lot and fee records. No orphan postings. |

For a fill use the current raw reference for the traded instrument and the latest permitted marks for other holdings. Require a complete valid cross-section for a published equity point. If marks are missing, reconcile quantities and cash, report valuation unavailable and halt. Never substitute zero or show an old equity value as current.

**Corporate actions.** Capture entitlement from a dated, sourced eligibility rule. Cancel pending orders before a unit-changing action. For a split or bonus, transform eligible shares and lot quantities with exact ratios, preserving total book basis for this economic P&L model. Adjust units of unsettled entitlements explicitly. Unsupported fractions, conflicting dates or missing terms stop the affected run. Recognise an eligible cash dividend once as income and a receivable, then transfer to cash on payment. Never credit both an adjusted mark and cash. A signal adjustment is separate from ledger income. Preserve basis on a verified rename. Unknown delisting proceeds must remain unresolved and prevent a complete performance claim.

**Fees.** Start with synthetic fee fixtures. Use Zerodha NSE equity delivery as the first reference profile for private research. Do not apply current charges retroactively. A schedule needs source URL, retrieval date, applicable dates, broker, segment, delivery type, side, component, taxable base, dependencies, minimum/cap, grouping key and rounding rule. Require exactly one applicable rule per component, including explicit exemptions. Cover brokerage, STT, exchange charges, SEBI fee, stamp duty, GST and DP charges. No real rates are assumed here. Post the difference between the rounded cumulative charge for a group and the amount already booked. Finalise at the specified boundary and reconcile any residual. Validate against a redacted contract note **and** funds statement before labelling costs broker-verified.

### Hand calculation for a future golden test

All numbers below are **synthetic paise**. The two fees are invented test amounts, never an Indian fee schedule. Start with 10,000. Request eight shares with a 1,100 ceiling and an eight-paise fee allowance. Hold 8,808, leaving 1,192 spendable. A volume cap permits only six shares. Cancel the remaining two.

| Event | Settled cash | Sale receivable | Economic shares | Open basis | Raw mark | Equity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Buy 6 at 1,000 and pay 6, cancel remainder | 3,994 | 0 | 6 | 6,000 | 1,000 | 9,994 |
| Settle the purchase | 3,994 | 0 | 6 | 6,000 | 1,000 | 9,994 |
| Sell 2 at 1,200 and pay 4 from cash | 3,990 | 2,400 | 4 | 4,000 | 1,200 | 11,190 |
| Receive sale proceeds | 6,390 | 0 | 4 | 4,000 | 1,200 | 11,190 |

Gross realised gain is 400, unrealised gain is 800 and fees total 10. Net gain is 1,190. The sale changes the type of asset held. Settlement alone must never change equity. Preserve these expectations independently in `docs/worked_examples.md` before writing fill or accounting code.

## 6. Research protocol

1. Register each attempted experiment before execution, including failures and abandoned variants. Record hypothesis, parent, universe vintage, folds, benchmark, parameters, inputs, policy versions, commit, seed and outcome. Report unique strategy variants separately from reruns and cost scenarios.
2. Split by exchange session across all instruments. Train, then validate on later sessions. Purge labels or holding outcomes extending into the next fold. For walk-forward evaluation, refit only on prior observations, freeze parameters per fold and concatenate non-overlapping out-of-sample returns. Define fold boundaries, warm-up, initial cash and pending-order policy before starting. Start independent folds flat and exclude warm-up from performance.
3. Lock the final date range and data hash before selection. Freeze the selected strategy, features, benchmark and scenarios before one final evaluation. Record access in an append-only registry. An exact replication can check the digest. Tuning after inspection consumes the holdout and requires a fresh one. A local owner can bypass a file lock, so disclose that limitation.
4. Use a predeclared buy-and-hold fixture with the same capital, investable instruments, start opportunity, corporate actions, costs, settlement and end marks. For multiple names allocate equal starting cash budgets and keep rounding residuals as cash. Disclose missing delistings, missing membership history and other coverage gaps prominently. Do not compare a survivor-only basket with a broad index as if their universes matched.
5. Re-run 0×, 1× and 2× cost scenarios through the engine. Proposed convention scales explicit scheduled fee amounts before final rounding and scales spread/slippage before tick rounding. Keep delay, capacity, data and selection fixed. Cost changes may change orders through cash limits. Record fills and rejections separately. Only 1× represents the chosen base assumptions. No promise that final returns are monotonic.

**Execution sensitivity.** Before viewing the final holdout, register the next eligible close as the primary model and a one-session additional delay as a stress case. Keep data, strategy, risk constraints and benchmark rules fixed. Run the benchmark under each matching convention. Report excess return, turnover, rejected orders and unfilled quantities side by side. Flag a sign change in excess return as timing-sensitive. Do not switch the primary result to the better outcome. A future next-open comparison requires the independent opening model in §2.

**Metric definitions.** Use daily end equity including idle cash, starting equity and open inventory. Report net P&L in INR and total return. For n valid return intervals use simple returns Eₜ / Eₜ₋₁ − 1, annualisation factor A disclosed in the manifest, compounded annual return (Eₙ / E₀)^(A/n) − 1, sample volatility × √A, and Sharpe = √A × mean(daily excess) / sample standard deviation(daily excess). Convert an explicitly chosen annual risk-free rate to a compounded daily equivalent. A zero rate must be labelled as an assumption. Maximum drawdown is the largest 1 − equity / running peak, including starting capital. Turnover is gross buys plus sells divided by mean daily equity, with no halving. Report distinct filled orders as trades, individual fills and closed lots separately. Return unavailable with a reason for missing marks, invalid denominators, insufficient history or zero Sharpe variance. Flag short samples and show absolute returns first. Publish losses and all attempted variants alongside any selected result.

## 7. Failure modes and tests that catch them

These are **planned tests**, not passing results. Write the failing accounting, fill and risk tests before implementation. Use hand calculations and an independent, slow reference ledger so the test cannot merely repeat a production formula. Keep generated counterexamples as small regression fixtures.

| ID | How the result goes wrong | Test and required observation |
| --- | --- | --- |
| T01 | Future prices, revisions, membership or an adjustment leak into a signal | Hypothesis mutates, appends or deletes everything after T, including a future split. Compare the economic prefix through T, including order sizing, rejections and equity. It must match byte for byte. |
| T02 | Calendar error, timezone conversion or delayed publication permits a premature fill | Submit after a close before a holiday and after a missed cutoff. Assert the exact eligible session from the fixture calendar. No same-bar fill, no fill before availability, no final-bar invention. Reject naive times. |
| T03 | Row order changes cross-sectional signals or which symbol gets cash | Shuffle CSV rows and same-time inputs for two competing symbols. Assert the same targets, approval winner, sequence and economic digest. A missing symbol fails the barrier. |
| T04 | Dirty history, stale marks or renames manufacture gains | Inject a duplicate, impossible OHLC, negative volume, unexplained jump, symbol reuse and missing required session. Expect explicit quarantine or halt. A verified rename preserves one lot history. |
| T05 | A close order sees tomorrow's liquidity, or several orders reuse volume | Change tomorrow's volume only. Today's quantity and hold stay fixed. For a matcher fixture with volume 21, half participation and two eight-share requests, allocate 8 then 2. Zero volume yields no fill. |
| T06 | Optimistic spread, rounding or gap prices improve execution | Put reference prices between model ticks and test both sides. Buys round adversely up, sells down. A bound-breaking gap cancels with zero postings. Doubling friction worsens a fixed unconstrained fill. |
| T07 | Concurrent orders spend the same cash or sell the same shares | Submit two requests each affordable alone but not jointly, then retry after releasing a hold. Only one may pass initially. Repeat for overlapping sales and with a fee that exceeds cash by one paise. A spy sees no denied order at execution. |
| T08 | A partial fill, cancellation or retry mutates a terminal order | Exercise all state pairs, including PARTIAL → PARTIAL and fill after cancel. Check quantity conservation and exactly one hold release. Illegal transitions abort without changing balances. |
| T09 | Retries double-book a trade or overwrite an earlier ID | Redeliver the same input, a fill under a new envelope and a fee posting. No second economic change. Change quantity under the same ID and require an integrity halt. |
| T10 | P&L drifts through FIFO rounding, fees or partial sales | Reproduce §5 and future worked examples exactly. Generate random buys, sells, partial fills, settlements, actions and cancellations. Compare every step with an independent lot ledger and all six invariants. |
| T11 | Unsettled cash or shares are reused early | Sell before a fixture settlement holiday. Deny a purchase dependent on proceeds until the due event. Deny selling unsettled purchases. Settlement leaves total equity unchanged. |
| T12 | A daily fee is charged per fill, or an obsolete schedule is used | Split one sale into several fills and orders with a synthetic per-instrument/day rule. Expect one grouped charge, a new charge next day and correct boundary-date rounding. Missing or overlapping rules block a costed run. |
| T13 | Split, bonus or dividend produces free profit | Transform ten shares at 100 into twenty at 50 with unchanged basis and equity. Test a bonus, open order cancellation, fractional entitlement halt and dividend receivable followed by payment. No double income. |
| T14 | A stale feed or unknown state still trades | Advance only the recorded clock past a deadline with a resting order. Assert latched halt, cancellation, stale valuation and zero exchange calls. A calendar holiday alone does not trip it. |
| T15 | Daily loss ignores fees or a rate window depends on CPU speed | Cross a configured loss boundary by one fee, including equality. Test submissions exactly at T−1s and T under different replay speeds. Decisions match and kill remains available. |
| T16 | Kill races a fill or disappears after restart | Queue kill and match at the same instant. No later fill, holds released, existing lots intact. Repeat just after a committed fill and restart. Preserve that fill and the kill latch. |
| T17 | Crash replay creates a second order, loses a hold or trusts a corrupt snapshot | Interrupt before and after each commit in a partial-fill run. Restore and compare suffix, balances, fee groups and full digest to uninterrupted execution. Corrupt a snapshot and rebuild. Corrupt or truncate committed history and halt. |
| T18 | Randomness, database order or host metadata changes results | Run twice in fresh processes with pinned inputs and seed, different host timezones and hash seeds. Compare exact canonical bytes and all three digests. A changed seed must change a seeded random fixture. |
| T19 | Backtest and paper diverge | Feed the same ordered session batches and controls at different delivery speeds. Compare decisions, fills, rejections and ledger after each batch. Recovery must not call strategy or matching again. |
| T20 | Tuning leaks through overlapping labels or repeated final-test access | A sentinel in the final period cannot affect fitting. Reject overlapping folds, a second selection query and attempts to hide failed variants. Verify the registry's variant count. |
| T21 | Costs, benchmark or survivor selection flatter a strategy | Use an identical strategy and benchmark and expect equal net curves. Include a lost constituent, then remove its history. Require a coverage warning and no unbiased-universe claim. Check 0×/1×/2× inputs and a fee-driven rejection. |
| T22 | Misleading dashboard statistics hide drawdown or count fills as trades | For equity 100, 120, 90, 108 expect 25% maximum drawdown and 8% total gain. Constant equity gives undefined Sharpe. Two fills of one order give one trade. Compare chart data and raw ledger totals. |
| T23 | UI reconnects show stale risk state or duplicate positions | Drop and repeat WebSocket sequences. Require a fresh snapshot on a gap, no duplicate application, visible stale state and confirmed kill sequence. Exercise mobile, empty, loading and error views. |
| T24 | A public demo exposes private records or order controls | Build with a private canary file present. Inspect all assets and source maps, block network and load the export. Only allowlisted synthetic records appear, with no canary, write path, credential, broker import or private request. |
| T25 | A supposedly local build secretly needs services or too much memory | Run the first synthetic proof offline with API, database and web stopped. Record peak memory and dataset size. Separately test durable recovery with local PostgreSQL. Fail a claimed 8 GB laptop target if the measured workload cannot fit. |
| T26 | Choosing the most flattering execution time creates a false edge | Use synthetic closes of 100, 120, 100, 90 for the strategy instrument and 110, 110, 110, 90 for the benchmark. Start both with 150, zero costs, sufficient volume and a ceiling of 130. Request one share after the first close. Mark at the fourth close. The primary buy at 120 loses 30 and the delayed buy at 100 loses 10. The benchmark loses 20 under both timings. Require opposite signs of excess return, a timing warning and retention of the primary model. |

**SPEC release traceability.** Gate 1 → T01–T03. Gate 2 → T02, T05–T08, T11. Gate 3 → T10–T13. Gate 4 → T05, T10, T12 and independently reviewed worked examples. Gate 5 → T09, T14–T17, T19. Gate 6 → T18. Passing these tests would establish behaviour on the tested inputs. It would not establish a profitable strategy or prove that daily prices were achievable.

## 8. Review of SPEC.md

Line numbers refer to the reviewed revision. These proposals leave the original specification unchanged.

| Lines | Finding | Proposed resolution |
| --- | --- | --- |
| 23–26 | A downloaded price CSV alone may lack point-in-time actions, old symbols, eligibility and delistings. A global adjustment can leak future information. | Require separate dated inputs. Start with synthetic actions. Flag unknown coverage and block unsupported economic events. |
| 30–32, 62 | “No fill before its signal” allows a fill at the signal instant and conflicts with the stronger next-bar requirement. OHLCV cannot identify queue position, exact spreads or millisecond latency. | Require strictly later eligible sessions and a recorded model. Default to §2. Treat capacity and costs as assumptions. |
| 33, 38 | A versioned rate alone cannot reproduce broker charges. Grouping, rounding, taxable bases and settlement are unspecified. | Support one documented delivery schedule first. Keep synthetic and verified schedules distinct. Never silently substitute zero. |
| 35–42 | No time in force, partial expiry, price protection, reservation, settlement, halt reset or simultaneous event rules. | Adopt §§3–5. The daily loss control is an observation-time stop. Events cannot guarantee an intraday loss ceiling. |
| 39, 66 | “Same inputs” lacks runtime, data revisions, commands and a canonical output boundary. Re-running a strategy on recovery can double-book. | Pin the manifest, hash economic outputs and recover from committed facts. |
| 45–50 | Benchmark, turnover, trade count, risk-free assumption and scope of cost multipliers are open. A local holdout can be inspected manually. | Pre-register §6 conventions and record access, failures and all variants. |
| 53–58 | A static public build cannot run a private backtest or kill a local engine. A phone cannot reach the laptop's loopback address. | Use a read-only synthetic export. Test responsive layout locally. Defer authenticated remote use. |
| 9–13, 52–69 | A data platform, reliable accounting engine, research protocol, durable paper system and responsive dashboard are too large for one student to validate at once. The release list also omits several important failure paths. | Keep v1 as a sequence of milestones. Add T11–T25 where applicable. Leave intraday, order books, native code, broker access and live decisions outside v1. |

### Suggested build order for one student

This is a proposed sequence for future prompts. It does not start another phase or renumber the owner's Phase 8.

1. **Offline proof.** Seeded data, calendar, manifest, validation and a deterministic event trace. Write worked examples and failing risk, accounting and fill tests first. Demonstrate one complete order, rejection, partial fill, kill and recovery with synthetic fees. A command-line report is sufficient.
2. **Private research.** Add one authorised CSV format, effective-dated reference data, settlement, one verified fee profile, actions, benchmark and cost scenarios. Block unsupported periods. Then add split discipline and experiment tracking.
3. **Durable paper simulation.** Add PostgreSQL, incremental session ingestion, timeout events, fault injection and parity checks. Prove restart from committed history before adding a web client.
4. **Presentation.** Build local API and dashboard, then generate a separate synthetic static export for the existing domain. Show the failed experiment, rejected order and reproducible ledger alongside performance.

### Source notes

Reviewed 14 December 2026. These links justify modelling boundaries. They are not a historical fee table or a substitute for an effective-dated input file.

- [NSE Clearing settlement cycle](https://www.nseclearing.in/clearing-settlement/capital-market/settlement-cycle) describes rolling settlement, holiday exclusions and different settlement types.
- [NSE corporate actions](https://www.nseindia.com/companies-listing/corporate-filings-actions) is a reference for checking symbol, purpose and relevant dates. Verify entitlement and payment details separately.
- [Zerodha DP charge examples](https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/what-do-dp-charges-mean) illustrate stock/day grouping for that broker. [Its funds statement guidance](https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/why-are-dp-charges-not-shown-in-the-contract-note) explains why a contract note alone misses DP charges. Use the [published delivery schedule](https://zerodha.com/charges/) only as a starting point for dated verification.
- [NSE daily reports](https://www.nseindia.com/all-reports) identifies CM-UDiFF Common Bhavcopy Final as the replacement for the discontinued cash-market CSV formats. Check the [NSE data policy](https://www.nseindia.com/market-data/nse-data-policy) before any private import.
