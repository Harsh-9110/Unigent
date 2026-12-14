# Unigent

A local research lab for Indian cash equities. **Phase 1 imports and checks daily market data.** It produces raw price and corporate action tables, a point-in-time signal view and a verifiable dataset manifest. It has no broker connection, strategy runner or order execution.

## Quick start

Use Python 3.12, [uv](https://docs.astral.sh/uv/) and GNU Make. Run these commands from the repository root on Linux, macOS or Windows with WSL2. CI uses uv 0.13.13. The first setup needs network access to fetch the locked wheels. No database service, API key or paid data is needed.

```sh
make setup
make check
make ingest SEED=42
make dev SEED=42
```

On Windows PowerShell without Make, run `uv sync --locked`, then `uv run --locked python -m src.data inspect --seed 42`. The CLI works from the project root.

| Command | Result |
| --- | --- |
| `make setup` | Synchronises the isolated environment against the checked-in lockfile. |
| `make check` | Checks formatting, lint, strict types and all unit, integration and property tests. |
| `make ingest` | Generates 142 synthetic bars across 71 sessions and two instruments, then validates and writes the snapshot. |
| `make ingest INPUT=examples/valid` | Imports the small four-session example. Set `STORE` to choose the output directory. |
| `make dev` | Runs the local data inspector with a DuckDB summary. It exits after printing the table. No port is opened. |
| `make backtest` | Verifies input readiness, then deliberately exits with status 2 because simulation is outside Phase 1. |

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

**Adjustment rules.** Signal history includes only bars published by the cutoff. It applies actions backward across earlier sessions only once their ex-date bar is available and their announcement is known. The factors are old/new for splits, old/(old + extra) for bonuses and (prior raw close − cash)/prior raw close for dividends. Intermediate factors use exact fractions and adjusted signal prices use Decimal. Only raw prices belong in future fills and accounting. No portfolio entitlements, tax or settlement postings are simulated here.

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

**Limits.** The initial importer validates a bounded in-memory slice. For large universes, supply smaller windows with sufficient reference history and measure memory first. The synthetic calendar is fictional. The Compose file reserves an optional loopback PostgreSQL service for a later phase. Leave its profile off for data work. There is no dashboard or performance report in this version.

See the [design](docs/design.md), [decision record](docs/decisions.md) and [progress](docs/progress.md).
