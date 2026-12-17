# Design decisions

14 December 2026 · [Design](design.md) · Documentation only

The owner delegated five choices before Phase 1. Record the following defaults in each applicable run manifest. Any change to capital, input vintage, execution convention or fee profile creates a new experiment configuration.

| Choice | Default | Why |
| --- | --- | --- |
| Simulated capital | ₹1,00,000, configurable in integer paise | Makes cash limits visible. Tiny test accounts still exercise one-paise boundaries. |
| Data | Seeded synthetic fixtures first. Later, private imports of permitted NSE CM-UDiFF Common Bhavcopy Final CSVs. | Synthetic cases isolate errors. Historical results require dated actions, membership, calendar and settlement coverage. Public outputs remain synthetic. |
| Execution | Next eligible session's close proxy, with one extra session of delay as a predeclared stress test | The day's full volume cannot be known at its open. Flag conclusions that reverse under a timing change. |
| Costs | Synthetic examples initially. Zerodha NSE equity delivery as the first documented fee profile. | Verify each applicable period, including DP grouping, before reporting broker-specific results. This choice requires no account or API connection. |
| Priority | Offline deterministic engine, then validated private research and durable paper simulation, then the dashboard | A reproducible trade trace and independently reconciled balances establish whether charts can be trusted. |

**Engineering decisions** — One writer per account, atomic postings, gross FIFO book basis and fees expensed once. Keep unsettled proceeds and shares unavailable until scheduled settlement. Verify identical results after a crash before relying on paper runs. Run everything locally and keep broker order paths absent.

**Limits** — These defaults do not specify real risk limits, charges, historical permissions or tradable prices. Unknown critical inputs block the relevant run. No capital commitment, paid subscription or deployment is needed.

## Phase 1 · Market data

- Use four explicit CSV inputs and a closed-day calendar so a missing weekday cannot silently disappear. A symbol maps to a dated instrument identity. Conflicts and absent expected sessions abort the entire import.
- Version snapshots by the canonical manifest hash. Hash the supplied CSV bytes, normalised tables, importer sources and policy. Record the synthetic seed. Keep private inputs and generated artifacts outside Git. ZIP provenance belongs to a later archive adapter.
- Preserve actual prices in integer paise. Build adjusted signal history at a supplied aware cutoff using exact ratios and Decimal. Defer shareholder entitlements and cash movements to the ledger.
- Use one action per instrument per ex-date until ordering and entitlement rules for combinations have independent test cases. The 3,000 basis point jump threshold is a configurable review policy.
- Keep development local. Use DuckDB for terminal inspection. The backtest command checks data and fails explicitly until a simulator exists. No live trading path.

## Phase 2 · Historical event engine

- The backtest uses the Phase 1 data loader, synthetic costs, one active order per instrument and an explicit next-eligible-close proxy. A priority queue runs one complete session at a time. Stable instrument order resolves simultaneous requests. A pending order is left open at the end of the input.
- The trusted strategy interface is synchronous. It receives immutable views of published data only. Built-in windows are bounded. The simulator fixes cash and share holds before any matching and checks each fill against its reservation.
- Assume settlement at the next observed session for this fixture. This does not model exchange settlement holidays. Dividends accrue on the pre-match position as receivables until a payment model exists. Unsupported fractional lot entitlements stop the run.
- Positive debits and negative credits must sum to zero per entry. Reconciliation compares journal balances, lot basis, actual cash and gross P&L. Reservations have no postings. Output uses exact JSON integers for local Python consumers. A future browser API must preserve paise beyond JavaScript's safe integer range.
- The CLI records synthetic source and seed or private input digest, model settings and a canonical trace. Its hash is a replay check within the same code and dependency environment. Durable recovery, a full risk gateway and dated Indian fee schedules remain separate work.

## Phase 3 · Research and estimated charges

Use the dated Zerodha delivery example in [the research protocol](research.md), with a separate check on eligible fills before posting. Retain per-share charges only for direct synthetic unit tests. Select moving-average parameters at 1× on expanding past data and freeze the choice before all cost and delay scenarios. Record every CLI study and child simulation in an append-only local SQLite registry. Save the final fifth for an explicit, single-use batch. Use a fresh, longer fictional dataset because Phase 2 already examined the full short sample.

## Phase 4 · Durable daily paper sessions

- Use the same session engine and risk gateway for historical backtests and paper replay. Use recorded time and a pinned feed, so changing CPU speed or pausing the process cannot change fills.
- SQLAlchemy Core supports local SQLite and loopback PostgreSQL. Keep the complete event batch, account head, fills and postings in one transaction. Compare revisions for ordinary writes. Lock and reread the latest account before an emergency stop.
- Reconstruct from committed events and verified input. Reject a changed run definition or inconsistent checkpoint. Limit restart to the built-in stateless strategies until a versioned state contract exists.
- Preserve the last fresh closing equity across outages. Clear a halt only by a recorded reset after checking freshness, connectivity, loss and reconciliation. See the [paper guide](paper.md) for the illustrative limits and drills.

## Phase 5 · Dashboard

Serve the private React build from the same loopback FastAPI process as the HTTP and WebSocket routes. Use the existing experiment registry, charge model and simulator for all backtests. Send monetary values as decimal integer strings and render them using BigInt. Replay uses its own durable SQLite account. Publish full sequenced snapshots to tolerate reconnects. A separate export embeds only synthetic results in one offline HTML file.

## Phase 6 · Standalone synthetic matching

Use input sequence for arrival priority and integer paise for limit prices. Resting orders set execution prices. The lab permits same-price size reductions in place. Repricing or adding size forfeits priority. Use independently implemented Python and C++20 cores and check both against a scan-based reference on small streams. Require identical replay bytes before timing large streams. Keep timing outside the core and keep synthetic queues separate from daily-bar execution.

The existing CLI and dashboard pin Python source digests. Adding a module can invalidate an earlier research or paper checkpoint. Keep the original checkout and store to reproduce those sessions. Running the book needs no market data or existing account.

## Phase 7 · Read-only publication

Ship one HTML file from a clean synthetic run. Keep the private dashboard, session API, replay engine and journals off the host. Select the static preview before importing private modules. Refuse invalid mode settings and reject an unmarked page. Explicitly include the bundled software and font notices. This sacrifices public reconfiguration in exchange for an offline, reproducible report.

Review both historical contents and paths. A checksum-shaped scanner hit is exempt only in the reviewed fields of the specific lockfile and benchmark report. Human review remains necessary for data provenance.

## Research integrity and Windows intake

- Keep file hashes for provenance and use a second hash of ordered, normalized bars and actions for local access decisions. Index older exposed and locked entries without rewriting them. Stop on missing or unverifiable history. Keep the original checkout for pinned experiments and accounts.
- Keep exact fractions through the moving-average comparison. A rounded one-third must never turn equal averages into a trade. Preserve decimal views for existing strategies. Reject sub-microsecond information loss, unknown order states and noninteger action terms before mutating the ledger.
- A stale observation invalidates model selection. Enforce virtual clock ordering, expire the final replay frame and count halts in metrics. Allow buy-and-hold to enter at the first evaluation close even with warm-up prices.
- Use one SQLite transaction for a dashboard paper command and its retry receipt. Publish the snapshot after commit. Pin the account to the normalized market and verify its environment separately. A legacy account requires explicit reconciliation.
- Start private Windows research with manual exports and an explicit review of actions. Empty calendar slots require user evidence. Permit no automatic conversion from session close to publication time. The wrapper cannot request the final test.

## Phase 8A · browser workspace

Use a user-controlled browser terminal with no forwarded port. Keep synthetic practice separate from the private data store. Default to credential-free replay. Restrict network access in the adapter to two fixed INDstocks read endpoints, disallow redirects and require hidden input. Never load credentials from arguments, environment files or CI. Require explicit confirmation before cloud access. Keep publication times independent of broker candle timestamps. Match dated symbols against ISINs and a complete, independently supplied calendar. Preserve the existing validation-first protocol. No order placement or changes to the public demo.

## Phase 8B · multiple hypotheses and observed sessions

- Freeze the candidate list and comparison windows before simulation. Record negative results and incomplete executions. Keep the final fifth locked. Do not automatically select a winner.
- Keep the rolling model and covariance allocator deterministic and CPU-only. Parallelise independent synthetic seeds with separate stores, preserving the order of reports. No paid services or new dependencies.
- Use manual completed daily reads in a private terminal. Pin the universe, verify previous trace bytes, reject revisions and commit the six paper accounts together. Keep forward actions independent of the retrospective dataset.
- Historical errors in charge coverage still stop research. Forward figures use a separately named, frozen scenario. Any future real-money project requires separate review, broker verification and explicit authorization.
- Size incremental buy requests proportionally against 85% of free cash, without assuming proceeds from simultaneous sales. Preserve the independent gateway checks. Record the original results and use fresh seeds for subsequent validation.
