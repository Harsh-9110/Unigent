# Quant Research and Execution Lab: Specification

## Goal
A trustworthy, reproducible platform to research strategies, backtest them with realistic costs and paper trade them. It is not a promise of profit. It should stand out through proof of correctness, not through a flashy dashboard.

## Scope of version 1
NSE cash equities, daily bars, long-only, no leverage, simulated orders only. One user. Runs on a laptop with 8 GB RAM.

## Stack
Python 3.12, NumPy, Polars, DuckDB, Parquet, FastAPI (REST and WebSocket), SQLAlchemy, PostgreSQL in Docker Compose, pytest, Hypothesis, ruff, mypy, React + TypeScript + Vite, GitHub Actions. Pin versions with a lockfile.

## Layout
src/{data,events,strategy,backtest,execution,risk,portfolio,api}/, web/, tests/{unit,integration,property}/, configs/, docs/, benchmarks/, docker-compose.yml, Makefile, README.md

## Event flow
data adapter -> event queue -> strategy -> risk gateway -> simulated exchange -> fills -> portfolio ledger -> metrics -> API -> dashboard

Backtest, replay and paper modes use the same events, strategy interface and risk checks.

## Requirements

### Data
- CSV import (files I downloaded myself; no scraping), instrument metadata, exchange holiday calendar.
- Checks: duplicate timestamps, OHLC consistency, missing sessions, symbol changes, suspicious price jumps.
- Raw files are never modified. Keep a manifest with a hash for every dataset.
- Splits, bonuses and dividends handled: adjusted prices for signals, actual prices for fills and accounting.
- Seeded synthetic data generator for tests and the public demo.

### Simulation
- Priority queue of market, signal, order, fill and clock events with a fixed tie-break order.
- A signal at the close can fill no earlier than the next bar.
- Configurable spread, slippage, latency, volume participation limit, partial fills, rejections.
- Indian charges (brokerage, STT, exchange charges, SEBI fee, stamp duty, GST, DP charges) in a versioned config with effective date and source link.

### Orders and ledger
- States: NEW, ACK, PARTIAL, FILLED, CANCELLED, REJECTED. Illegal transitions raise errors.
- Unique client order IDs; a repeated event has no second effect.
- Ledger reconciles cash, positions, fees and realised and unrealised P&L after every fill.
- Restart rebuilds state from the event log and reconciles.

### Risk
Max order value, max position, cash check, stale data, max daily loss, max orders per second, duplicate ID, and a kill switch that blocks new orders and cancels open ones. Every rejection is logged with a reason.

### Research honesty
- Buy-and-hold and moving-average crossover are test fixtures, not recommendations.
- Chronological train, validation and test split; the final test set is locked.
- Walk-forward runs; costs at 0x, 1x and 2x; compare with a benchmark.
- Log every experiment (parameters, code commit, data hash, seed), and show how many variants were tried.
- Report net P&L, annualised return, volatility, Sharpe (state the risk-free rate), max drawdown, turnover, trade count.
- State survivorship bias where delisted stocks are missing.

### Dashboard
Run a backtest, compare runs, equity and drawdown charts, positions, order timeline, fills, risk rejections, kill switch. Clear empty, loading and error states. Works on mobile.

### Security and deployment
- Default: everything local, bound to 127.0.0.1.
- DEMO_MODE: read-only, synthetic data, no credentials, no broker code loaded. This is the only public version, on my own domain using a free static host such as Cloudflare Pages.
- Private remote access, if ever needed: Cloudflare Tunnel with an access login in front. Never an open port.

## Release tests (all must pass)
1. Changing or deleting future data never changes past decisions (property test).
2. No fill before its signal; no overspending; no selling shares not held.
3. Ledger reconciles after random order sequences (Hypothesis).
4. Partial fills and fees match hand-calculated examples in docs/worked_examples.md.
5. Duplicate events are harmless; stale feed halts trading; restart recovers.
6. Two runs with the same inputs give identical output hashes.

## Later (not version 1)
Intraday replay; synthetic limit order book with price-time priority; a C++ or Rust matching core benchmarked against Python (p50, p95, p99, with hardware and method); read-only broker data adapter; live trading behind separate gates.
