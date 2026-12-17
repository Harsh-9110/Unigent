# Unigent · SIMULATED

**[Windows and Codespaces walkthrough](docs/forward.md)** · Run `lab` for five strategies versus buy-and-hold, `stress` for 24 parallel synthetic trials or `forward` for manual daily observations. All accounts use virtual funds. Real profitability remains unverified.

**[Open in GitHub Codespaces](https://codespaces.new/Harsh-9110/Unigent/tree/phase-8b-paper)** · Run `bash online.sh` in the browser terminal to start with virtual capital and fictional prices. [Online guide and privacy limits](docs/online.md)

[Open the read-only demo](https://demo.unigent.me) · [Three-minute walkthrough](docs/demo_script.md) · [Release checks](docs/release.md)
**Windows private research** · [Run the five-stock study](docs/nse_windows.md) using your own permitted CSVs or ZIPs. Start with validation and leave the final period locked.


Unigent is a local lab for testing trading ideas under Indian cash-equity assumptions. Follow a decision from the price visible at the time through order acceptance, execution, settlement and the cash journal. All trades are simulated. An optional private INDstocks connector reads prices and identifiers. No broker order endpoint is implemented.

**Start with a loss.** In the public example, a moving-average rule finishes ₹232.12 below its ₹1,00,000 starting balance. Select **Compare** to see why trade count and fees matter, then find O592 under **Orders** and **Fills** to distinguish the price limit from the execution price. Both reports come from the engine on the same 71 fictional sessions with seed 42 and 1× costs.

| Public demo | Net P&L | Fees included in P&L | Fills |
| --- | ---: | ---: | ---: |
| Moving average, 3/10 sessions | −₹232.12 | ₹170.52 | 19 |
| Buy & hold | −₹54.31 | ₹7.11 | 2 |

## Architecture

```mermaid
flowchart TD
    subgraph Local["Local research and paper replay"]
        CSV["Private CSV or synthetic bars"] --> Validate["Validate and seal dataset"]
        Validate --> Clock["Session events and visible history"]
        Clock --> Strategy["Strategy targets"]
        Strategy --> Orders["Order checks and reservations"]
        Orders --> Exchange["Daily exchange simulation"]
        Exchange --> Ledger["FIFO ledger and settlement"]
        Ledger --> Reports["Backtest reports"]
        Clock --> Risk["Paper risk gateway and kill switch"]
        Risk --> Paper["Paper broker and recovery journal"]
        Reports --> API["Loopback FastAPI"]
        Paper --> API
        API --> UI["Private React dashboard"]
    end
    subgraph Build["Isolated release build"]
        Seed["Synthetic generator, seed 42"] --> Runs["Same backtest engine in a temporary store"]
        Runs --> Guard["Check two baseline reports and assets"]
        Guard --> HTML["Single HTML file"]
    end
    HTML --> Browser["Public read-only dashboard"]
```

The static host serves only the generated file. All chart and table interactions run in the visitor's browser. The [Python and C++20 order books](docs/order_book.md) consume separate synthetic order streams. Their queues never determine daily-bar execution prices. See the [design and ledger invariants](docs/design.md).

## Limitations

- The demo is a short, full-sample illustration on two fictional instruments. Annualised statistics can be extreme. Its ranking provides no evidence of a tradable edge. The local [walk-forward protocol](docs/research.md) has separate training, validation and locked test periods.
- Daily bars cannot reconstruct queue position or intraday liquidity. Fills use a protected next-close proxy, volume caps, spread and slippage. Settlement uses the next observed session. Fees are dated estimates. Ending positions remain marked to market without forced liquidation.
- Private datasets can omit delisted companies, introduce survivorship bias or miss corporate actions. A valid file can still contain incorrect history. Check the source, publication times and data rights.
- The demo cannot run new strategies, change paper accounts or send orders. The private app assumes one trusted local user. Keep it on loopback and keep private datasets and journals outside Git.

## Run the read-only version

After `make setup`, use `make demo` and open `web/dist-demo/index.html` offline. For a local preview run `DEMO_MODE=1 make dev` and visit [127.0.0.1:8000](http://127.0.0.1:8000). See the [PowerShell instructions](docs/release.md#build-on-windows). To verify repository history from a complete checkout, run `make audit-history` and review the listed data files.

## Run the private lab

Use Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 24 with npm and GNU Make. The full test suite and native book also need a C++20 compiler such as g++ 14. Run these commands from the repository root on Linux, macOS or Windows with WSL2. CI uses uv 0.13.13. The first setup needs network access to fetch the locked wheels. No database service, API key or paid data is needed.

```sh
make setup
make check
make ingest SEED=42
make inspect SEED=42
make backtest SEED=42
make backtest SEED=42 STRATEGY=hold
make research
make paper COUNT=12
make paper
make paper ACTION=reconcile
make dev
```

Open [the local dashboard](http://127.0.0.1:8000) after the last command starts the server. See [Windows commands, API and offline demo](docs/dashboard.md). The dashboard starts with two synthetic backtests. Its paper account is separate from the CLI account.

| Command | Result |
| --- | --- |
| `make setup` | Synchronises the isolated environment against the checked-in lockfile. |
| `make check` | Checks formatting, lint, strict types and all unit, integration and property tests. |
| `make lob` | Compile the C++20 order book. See the [worked replay](docs/order_book.md). |
| `make verify-lob` | Compare seeded Python and C++ replies, fills and final queues byte for byte. |
| `make bench-lob` | Verify all inputs, then measure p50, p95, p99 and batch throughput. See [measured results](benchmarks/results.json). |
| `make ingest` | Generates 142 synthetic bars across 71 sessions and two instruments, then validates and writes the snapshot. |
| `make ingest INPUT=examples/valid` | Imports the small four-session example. Set `STORE` to choose the output directory. |
| `make dev` | Build React and serve FastAPI on 127.0.0.1:8000. Stop with Ctrl+C. |
| `make demo` | Export a synthetic, read-only offline HTML page. |
| `make e2e` | Build both versions and run Chromium tests. See the browser setup in the dashboard guide. |
| `make inspect` | Runs the local data inspector with a DuckDB summary. It exits after printing the table. No port is opened. |
| `make backtest` | Runs the moving-average fixture. Use STRATEGY=hold for buy-and-hold. Use CONFIG to select another simulation TOML. |
| `make research` | Run four walk-forward folds, compare 0×, 1× and 2× costs and freeze the selection. The last fifth stays locked. |
| `make paper` | Start or resume [durable paper replay](docs/paper.md). Use ACTION=status to inspect the account or ACTION=kill COMMAND_ID=stop-1 to halt it. |

## Research and test access

See the [measured cost comparison](docs/validation.md) and [methodology](docs/research.md). On PowerShell run `uv run --locked python -m src.data research`. The default study uses a new 500-calendar-day synthetic sample with seed 314159. Use `RESEARCH_SEED` to designate an independent experiment. The shorter standalone example retains seed 42. Run `make backtest COST=0`, `make backtest COST=1` or `make backtest COST=2` for a full-sample diagnostic on that shorter fixture.

For permitted private inputs, start directly with `make research INPUT=private/my-sample` using **at least 63 sessions**. Use the same store for the project. Inspecting or fully backtesting the data through the CLI first disqualifies that sample from new holdout claims. The test command is intentionally separate. Read the single-use warning in the methodology before using it.

## Run and audit a simulation

On PowerShell use `uv run --locked python -m src.data backtest --seed 42 --strategy ma`. For an existing dataset replace DATASET_PATH in `uv run --locked python -m src.data backtest --bundle DATASET_PATH --strategy hold`. Use the directory of a sealed dataset, including the digest as its last path component. You can also pass a private CSV folder with `make backtest INPUT=private/my-sample`. The CLI applies a dated delivery fee estimate. Settlement still uses a next-observed-session assumption.

The default [simulation configuration](configs/simulation.toml) uses ₹1,00,000, integer paise, the [dated cost schedule](configs/india.toml) and a one-paisa tick. Spread is the full width in basis points. Half applies to each side, plus slippage. Protection is relative to the decision close. Delay counts **extra** sessions after the next eligible session. Participation limits the fraction of daily volume available to an already accepted order. All fields are required. The estimate has not been matched to a private contract note or funds statement.

The output is a canonical UTF-8 JSON file at `artifacts/datasets/runs/<sha256>.json`. It contains the pinned dataset digest and seed, parameters, events in processing order, all order outcomes, fills, end-of-session balances and signed journal entries. Money is represented as integer paise. Use an integer-preserving reader. Compare file hashes with `sha256sum` or PowerShell's `Get-FileHash`. The source and environment must be held fixed when comparing reruns.

### How a decision becomes a fill

1. Settle prior purchases and sales at the next observed session. Apply effective corporate actions. Cancel outstanding orders before a share-unit change. Dividends stay receivable because these inputs have no payment dates.
2. Publish a complete session. Only previously accepted orders can match. The next-close proxy consumes volume after the bar becomes available. A late decision that missed the eligible close cancels. A gap beyond protection or zero capacity also cancels. Partial fills expire after one session. The engine never invents a final fill.
3. Reconcile gross FIFO basis, cash, costs, settlements and P&L after each fill. The journal uses positive debits and negative credits. Cash on hold still belongs to the account. A pending card charge works the same way, reducing spendable money before the account is debited.
4. A trusted local strategy implements [on_close(view)](src/strategy/interface.py) and returns target whole-share counts by stable instrument ID. Its read-only snapshot includes adjusted price windows, raw closes, ownership and available cash. Optional positive `lookback` limits the history provided. Omitted IDs retain pending orders. A changed target cancels and replaces an outstanding order. An unchanged pending target keeps its original eligibility. Targets are processed in ID order against shared cash.
5. Each order reserves the worst permitted buy cost and fees, or settled shares and sale fees. It can be rejected for insufficient cash or shares. Sale proceeds and unsettled purchases remain locked until settlement.

The standalone backtest fixtures use ten shares per instrument. Research uses equal starting cash budgets. Buy-and-hold submits a single initial target. The moving-average fixture targets ten when the three-session average exceeds the ten-session average, otherwise zero, after warm-up. These are deterministic engineering examples. Their results on fictional prices provide no evidence of investment performance.

### Verify the release checks

Read [the six hand calculations](docs/worked_examples.md) and run `uv run --locked pytest -q tests/integration/test_worked.py tests/property/test_release.py tests/unit/test_orders.py tests/integration/test_cli.py tests/unit/test_gateway.py tests/integration/test_paper.py`.

| Requirement | Evidence |
| --- | --- |
| 1. No future information | Change future prices, volume and corporate actions, truncate the data and compare every earlier event. |
| 2. Funding and timing | Reject unowned shares, duplicate spending and early fills. Check partial expiry, delayed publication and simultaneous symbols. |
| 3. Ledger accuracy | Hypothesis compares each session with an independent per-share FIFO model. Rebuild account totals from balanced postings. |
| 4. Partial fills and fees | Compare the hand-calculated trades with executed quantities, cash, fee postings and expired remainders. |
| 5. Recovery | Interrupt a fill with a hard process exit, replay duplicates, simulate stale and disconnected feeds, and corrupt saved rows. Check the recovered state and the kill latch. |
| 6. Replay | Compare canonical bytes and SHA-256 in repeated runs, reordered inputs and independent CLI processes in different timezones. |

The simulator uses a recorded clock and a simplified settlement schedule. The [paper controls](docs/paper.md) work on session boundaries. No background service monitors a live feed. A missing mark for a held or pending instrument stops the simulation. Only use trusted Python strategies. The snapshot boundary is not a sandbox for untrusted code.

### Reproduce a corporate action by hand

```sh
uv run --locked python -m src.data inspect --input examples/valid --instrument LAB1 --as-of 2025-01-06T11:00:00Z
```

The first raw close is ₹100. After the 2-for-1 split becomes observable, that historical close reads 5,000 paise for signals. The next session's 1-for-1 bonus brings it to 2,500 paise. The ₹1 cash dividend brings it to 2,400. Before the split you see the original 10,000 paise. It is like comparing the price of a whole pizza with the price of half a pizza. A change in the unit alone should not look like a loss.

## Private input contract

Create a folder under `private/` following [the fictional example](examples/valid). Pass it with `make ingest INPUT=private/my-sample`. Supply four UTF-8 CSVs, ISO dates and explicit timezone offsets. Preserve originals separately. Only manually obtained, permitted files belong here. No automatic data download or scraping occurs.

| File | Meaning |
| --- | --- |
| [bars.csv](examples/valid/bars.csv) | Raw daily OHLC in rupees, whole-share volume, trading session, symbol and EQ series. Zero volume is valid. Reject negative quantities, nonpositive prices or fractions of a paisa. |
| [calendar.csv](examples/valid/calendar.csv) | One row per civil day in the covered range. Use the actual close in Asia/Kolkata and an explicit publication timestamp, or CLOSED with empty availability. Include weekends and holidays. No weekday inference on private data. |
| [instruments.csv](examples/valid/instruments.csv) | Stable instrument IDs and inclusive symbol validity windows. A rename retains its ID. Adjacent windows must join on consecutive calendar dates. Each active instrument needs one bar per open session. |
| [actions.csv](examples/valid/actions.csv) | Unique ID, instrument, kind, ex-date, time first known and terms. Header only when no actions exist. SPLIT uses new shares per old share. BONUS uses extra shares per old share. DIVIDEND uses gross cash in rupees per share. Leave inapplicable fields empty. |

The bars reader also projects `TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol` from a UDiFF-style CSV with extra columns. This mapping was tested with synthetic rows. Prepare an EQ-only slice matching the metadata, one header and ISO session dates. Full mixed-series exchange ZIPs are outside this importer. Keep the original [NSE reports](https://www.nseindia.com/all-reports) private and check [usage terms](https://www.nseindia.com/market-data/nse-data-policy). The importer hashes the four supplied CSVs, not an upstream archive.

**Adjustment rules.** Signal history includes only bars published by the cutoff. It applies actions backward across earlier sessions only once their ex-date bar is available and their announcement is known. The factors are old/new for splits, old/(old + extra) for bonuses and (prior raw close − cash)/prior raw close for dividends. Intermediate factors use exact fractions and adjusted signal prices use Decimal. Only raw prices belong in future fills and accounting. This data view never posts money. The simulator records share changes, sale settlement and dividend receivables separately.

The importer rejects multiple actions for one instrument on one date, unavailable terms at publication, an ex-date without a previous bar and nonpositive dividend-adjusted reference prices. Unexplained close-to-close moves above the configurable [threshold](configs/validation.toml) abort the import. The default 30% is a research filter. Investigate flagged data before changing it. Entirely absent metadata, missing actions below the threshold and inaccurate supplied calendars cannot be discovered reliably from prices alone.

### Inspect and verify

Each accepted dataset goes under `artifacts/datasets/<sha256-of-manifest>/`. The manifest records file and table digests, validation policy, importer source fingerprint, seed where applicable, units and coverage. A byte-preserving copy of each input lives in `raw/`. Polars writes `bars.parquet` and `actions.parquet` in stable order with UTC timestamps and integer paise. Only complete snapshots are published. Repeating an import checks existing files and never overwrites a corrupted snapshot.

```sh
# Replace DATASET_PATH with the directory printed by make ingest.
uv run --locked python -m src.data verify --bundle DATASET_PATH
uv run --locked python -m src.data inspect --bundle DATASET_PATH
uv run --locked pytest -q tests/integration/test_import.py -k bad_file
```

Every file in [examples/broken](examples/broken) replaces only `bars.csv` in a temporary copy of the valid example. Tests require a matching error and no published output. The rejected cases cover duplicate bars, invalid OHLC, missing sessions, obsolete symbols, jumps, negative volume, closed sessions and sub-paisa prices.

**Limits.** The initial importer validates a bounded in-memory slice. For large universes, supply smaller windows with sufficient reference history and measure memory first. The synthetic calendar is fictional. The Compose file provides an optional loopback PostgreSQL service for CLI paper replay. Leave its profile off for data work. The full trace is kept in memory. No live execution or verified historical profitability is included.

See the [design](docs/design.md), [decision record](docs/decisions.md) and [progress](docs/progress.md).
