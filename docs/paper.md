# Paper replay and failure recovery

This local daily simulation reads a validated historical snapshot. It has no live order route. The trade calendar and recorded receipt times advance the clock. Leaving a laptop idle cannot advance the simulation.

## Start, stop and resume

Run from the project root after `make setup`. Use the same store, run ID, strategy, configuration, source files and seed on each call. A run ID identifies one account within its database.

```sh
make paper RUN_ID=example COUNT=12
make paper RUN_ID=example ACTION=status
make paper RUN_ID=example
make paper RUN_ID=example ACTION=reconcile
```

On Windows with uv, the equivalent first command is `uv run --locked python -m src.paper run --run-id example --count 12`. Use `uv run --locked python -m src.paper --help` for the other flags. Without COUNT, replay advances to the next halt or the end of input. COUNT counts additional sessions. The cursor counts complete sessions. JSON amounts are paise and quantities are shares. A stale balance is informational only. Check `fresh`, `connected` and `halt` together.

A seed-42 run of the default moving-average fixture produced these results locally.

| Checkpoint | Fills | Open orders | Equity | Fees |
| --- | ---: | ---: | ---: | ---: |
| Session 12 | 1 | 0 | ₹99,997.33 | ₹2.37 |
| Session 71 after reopening | 19 | 1 | ₹99,767.88 | ₹170.52 |
| Session 71 uninterrupted | 19 | 1 | ₹99,767.88 | ₹170.52 |

On the Phase 7.1 checkout both final traces hashed to `89c9012478165f182cbd6135c4d10ed287f336c4e99c36a5148c5f88fb79fcd2`. The pending order stays reserved because there is no next bar. The fictional prices only exercise the software.

## Operator drills

In a fresh account the buy-and-hold fixture requests two orders. Kill before the second session and inspect the released holds. The cancellation is permanent. Reset allows new decisions and never resurrects an old order.

```sh
make paper RUN_ID=drill STRATEGY=hold COUNT=1
make paper RUN_ID=drill STRATEGY=hold ACTION=kill COMMAND_ID=k1
make paper RUN_ID=drill STRATEGY=hold ACTION=status
make paper RUN_ID=drill STRATEGY=hold ACTION=step
make paper RUN_ID=drill STRATEGY=hold ACTION=reset COMMAND_ID=r1
```

After a disconnect, reconnect and process a complete fresh session while halted. Verify the account before deliberately resetting.

```sh
make paper RUN_ID=link COUNT=12
make paper RUN_ID=link ACTION=disconnect COMMAND_ID=d1
make paper RUN_ID=link ACTION=reconnect COMMAND_ID=c1
make paper RUN_ID=link ACTION=step
make paper RUN_ID=link ACTION=reconcile
make paper RUN_ID=link ACTION=reset COMMAND_ID=r1
make paper RUN_ID=link
```

To simulate silence, run `make paper RUN_ID=late COUNT=1` with a new account. The next publication is due at 11:00 UTC on 2 January 2025. Run `make paper RUN_ID=late ACTION=tick AT=2025-01-02T11:05:01Z COMMAND_ID=t1`. Trading halts. Use ACTION=step twice on that account to ingest the late session and the next fresh session before resetting. STEP can trade when the account is active. No daemon produces timeout events. Use a tick or supply AT as the virtual receipt time of a step.

| Condition | Enforced behaviour |
| --- | --- |
| Kill or disconnect | Serialize against the latest committed head. Cancel remaining quantities and release holds. Preserve committed fills, positions and receivables. |
| Missed deadline or gap | Cancel and halt before matching. Out-of-order frames cannot advance the cursor. Catch up in order. |
| Duplicate session or control | Ignore the exact retry. A different payload under a known identity latches CONFLICT. Preserve the database for investigation and use a new run after verifying the source. |
| Reconnection or fresh prices | Continue marking and settling when connected. The halt stays in place until a successful reset. |
| Reset | Rebuild and compare state first. Require a connected, fresh account with no unresolved loss breach or identity conflict. |
| Failed write or lost acknowledgement | Discard the handle. Reopen with ACTION=status and verify the cursor. An interrupted batch either committed in full or must be replayed. |

Use a unique COMMAND_ID for each intended control and reuse it for a retry with the same arguments. The Python CLI returns 2 for an ignored or refused control, an unavailable step or a halted run, and 1 for an operational failure. GNU Make reports its own nonzero status on failure. Confirm the returned halt before assuming a stop took effect. RUN and STEP advance by position, so inspect the cursor before repeating those commands. Python callers can resubmit the identical indexed frame safely.

## Risk policy and timing

[The paper policy](../configs/risk.toml) contains illustrative account limits. The default backtest uses the same values. Use `RISK=path/to/file.toml` for a new paper run or pass a Limits object to the Python engine for a custom comparison. A missing or malformed field stops the paper CLI.

- Cap each order at ₹1,00,000 and projected holdings per instrument at 10,000 shares including pending buys. Check gross value at submission and execution. Reserve worst-case cash and fees or settled shares and fees. A corporate action can increase holdings above the cap. Further increases through buys are blocked.
- Count up to 20 unique attempts per virtual second in the interval (T − 1 second, T]. A denied attempt consumes capacity. Cancels and emergency commands bypass this throttle.
- Require publication within two hours of close and delivery within five minutes of scheduled availability. The deadline follows the next expected session, including holidays. An exact boundary is allowed.
- A loss of ₹5,000 or more since the last fresh closing equity latches a halt. Marks include fees, unsettled balances and dividend entitlements. The first baseline is opening cash. Stale marks cannot replace it. Loss is checked after eligible fills and before new signals. Gaps can exceed the threshold.

## Storage and reconciliation

SQLite defaults to `artifacts/datasets/paper.sqlite3`. For PostgreSQL, set POSTGRES_PASSWORD privately, run `docker compose --profile paper up -d` and supply UNIGENT_PAPER_DB as a local SQLAlchemy URL of the form `postgresql+psycopg://unigent:<encoded-password>@127.0.0.1:5432/unigent`. Keep credentials outside Git and shell history. Use the same database for every invocation. The CLI honours the research store's dataset lock and records full exposure. Never use a reserved final sample for paper drills.

Each session or control commits its event batch, hash chain, fill rows, journal entries and account checkpoint together. A stale writer cannot overwrite a newer revision. The CLI pins the dataset, source and dependency digest, strategy parameters, charge schedule and limits. A changed input requires restoring the original environment or choosing a new account.

Startup checks the chain from genesis, restores the published windows, settlements, actions, holds, fills and control state, then compares balances, orders, fills and journal rows. It never calls the strategy or rematches old orders. A mismatch blocks startup. Preserve a copy, inspect the mismatch and restore a verified backup. Hashes in the same database cannot detect a malicious rewrite of the entire history or the loss of the entire database.

Use one writer per account. Only the two built-in stateless fixtures support restart. Recovery scans the complete history and is intended for small daily datasets. Reconciliation compares local records only. There is no external custody statement, live feed, background watchdog or intraday stop.

Run `uv run --locked pytest -q tests/unit/test_gateway.py tests/integration/test_paper.py`. The hard-exit test kills a separate Python process after the fill insert and before the postings. The next process checks the original cursor, retries the session and verifies the final trace against a clean simulation. CI also exercises a PostgreSQL restart. The hard-exit test uses SQLite.

After the final replay frame, a virtual tick later than that frame's publication plus the configured lag allowance makes the feed stale and cancels working orders. A reset cannot make a stale feed fresh. A retained kill reason may still be visible. Order reviews reject times before receipt and times beyond publication plus the lag allowance. Receipt delays consume that allowance.
