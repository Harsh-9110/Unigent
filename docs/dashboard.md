# SIMULATED dashboard

Run the commands below from the repository root. The private version needs Python 3.12, uv, Node.js 24 and npm. Everything runs on one laptop. No broker account is involved.

## Windows PowerShell

```powershell
uv sync --locked
npm --prefix web ci
npm --prefix web run build
uv run --locked uvicorn src.api.app:local --factory --host 127.0.0.1 --port 8000
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). On Linux, macOS or WSL, the equivalent is `make setup` followed by `make dev`. Stop with Ctrl+C. After changing React code, rebuild before restarting. Use one server process with one worker. Keep the private app on loopback.

## Check a result

1. Open **Overview**. The first launch computes the moving-average crossover and buy-and-hold baselines on the same seed-42 data. The 71 daily sessions, instruments and prices are fictional. Each report comes from the engine and has a SHA-256 ID.
2. Select **Run backtest**, change the windows, share count or cost multiplier and submit. The action records an experiment, saves a canonical trace under the store's runs directory and shows its results. Identical traces share a catalog entry. The experiment registry retains the individual attempts.
3. Select **Compare runs**. Choose A and B on the same dataset. A is the solid curve, B is dashed. Toggle the second legend entry to hide it. Changing A also changes the report shown on Overview. Verify costs and target sizes before attributing any difference to strategy. The traces may differ in several settings.
4. Select **Drawdown**. The chart shows signed percentage change from the running peak, starting with initial capital. The maximum drawdown card reports the magnitude. The last 20 or 40 sessions retain the full history's peak. Hover or use the arrow keys to inspect daily values. The chart spacing counts trading sessions.
5. Inspect **Positions**, **Order activity** and **Risk review**. The timeline shows order transitions, including cancels and partial fills. Use the order ID to link fills to decisions. A risk rejection and an exchange cancellation have distinct states. Tables scroll horizontally on narrow screens.

These are full-sample diagnostics. A short sample can produce extreme annualised statistics. Risk-free rate, fees and annualisation assumptions appear under **View all metrics**. There is no automatic end liquidation. Missing delisted instruments can bias private results.

For your own validated CSV data use `make dev INPUT=private/my-sample`. The server operator selects the source at startup. There is no upload or arbitrary path parameter in the HTTP API. Opening the dashboard marks the entire dataset exposed in the shared experiment registry. The server refuses a locked research vintage. A dataset outside the configured charge dates requires a supported fee schedule.

## Paper replay

The dashboard owns an independent, persistent SQLite paper account for the selected dataset. It starts at session zero with the moving-average fixture and 1× costs. It never routes an order outside the simulation. The [CLI paper drills](paper.md) use separate accounts. The dashboard kill switch cannot stop other accounts.

Advance with **Next session**. The kill switch confirms the target, cancels open paper orders and retains prior fills. Reconnecting after a feed disconnect requires a fresh session and an explicit reset. A dropped browser socket is different from a simulated feed disconnect. The UI flags the last known snapshot, disables ordinary steps and reconnects for a fresh snapshot. A browser reload alone cannot reset a halt. There is no autonomous market clock.

The default store is `artifacts/datasets`. Keep its experiment registry, market snapshot and dashboard files together. A changed engine or configuration can prevent a pinned account from reopening. Restore its original environment to inspect it. Never delete a checkpoint to bypass an integrity failure.

## HTTP and WebSocket contract

| Route | Purpose |
| --- | --- |
| GET /api/session | Obtain an in-memory token from the local page origin. |
| GET /api/runs | List distinct dashboard reports, newest new digest first. |
| POST /api/runs | Run a validated strategy with strategy `ma` or `hold`, shares 1–100000, fast and slow windows with 1 ≤ fast < slow ≤ 250 and cost 0, 1 or 2. |
| GET /api/runs/{id} | Read the curve, metrics, final positions, order states, timeline, fills, halts and rejection reasons. |
| GET /api/paper | Read the most recent committed paper snapshot including the event sequence. |
| POST /api/paper/{action} | Send step, kill, disconnect, reconnect or reset with the last observed integer seq. Inspect the returned halt after a reset. |
| WS /api/stream | Receive a complete paper snapshot at connection and after changes. New snapshots replace older ones and can skip intermediate sequences. |

Write requests require the same local HTTP Origin, X-Session token and a unique Idempotency-Key. Reuse a key only for an exact retry. A stale non-emergency command returns 409. Kill targets the latest committed account. Invalid inputs return 422, invalid write credentials return 403. A local session token protects browser writes and does not provide multi-user authentication. Keep untrusted local programs away from the account store.

Money is encoded as signed integer paise strings. The UI uses BigInt for currency labels and converts values to numbers for drawing scaled axes. Dates identify exchange sessions. Ratios use the engine's decimal strings.

## Read-only demo and tests

Run `make demo` and double-click `web/dist-demo/index.html`. This self-contained page embeds two freshly computed synthetic reports, fonts, scripts and styles. Only that file is intended for static hosting. The demo ignores private input settings and never connects to FastAPI or loads the paper broker. With `DEMO_MODE=1 make dev` the local factory serves only that file at `/` and `/index.html`. The private factory refuses to start. The default `DEMO_MODE=0` enables the private loopback workspace. See the [release checklist](release.md) for PowerShell commands and publication boundaries.

```sh
make check
cd web
npx playwright install chromium --only-shell
cd ..
make e2e
```

The browser suite uses temporary synthetic stores, two loopback ports and production builds. It checks engine values after form submission, comparison, risk and empty positions, cross-tab cancellation and refresh, a narrow layout and the static page with networking disabled. Use CHROMIUM_PATH to select an existing Chromium executable.

## Recovery after an upgrade

The simulated dashboard account is keyed by normalized market observations. Each accepted step or control and its retry receipt commit together. After a dropped reply, repeat the same request with its original key and sequence to recover its response. Refresh for the latest account state. Earlier dashboard accounts named `dashboard-<dataset>.paper.sqlite3` require the original checkout for reconciliation. The new application refuses to silently replace one on the same market. Back up the full store before upgrading.
