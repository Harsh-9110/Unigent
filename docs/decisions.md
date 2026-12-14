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
