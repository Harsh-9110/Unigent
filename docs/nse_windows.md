# Five-stock research on Windows · SIMULATED

**Question for this run** — In four unseen validation windows, did the selected moving-average rule finish ahead of an equal-budget buy-and-hold basket after estimated costs? The final period stays sealed. This workflow has no broker connection, downloader, upload, dashboard startup or final-test command.

## 1. Prepare the laptop

Use Windows PowerShell or Command Prompt with [Git](https://git-scm.com/download/win) and [uv](https://docs.astral.sh/uv/getting-started/installation/). If uv is missing, run `winget install --id=astral-sh.uv -e` and reopen the terminal. Work outside OneDrive or other synced directories if prices must remain local. A fresh checkout is simplest.

```powershell
git clone --branch phase-7-1/research-integrity https://github.com/Harsh-9110/Unigent.git Unigent-research
cd Unigent-research
uv python install 3.12
.\research.cmd init --start 2025-01-01 --end 2025-12-31
```

Change the dates **before** running init. This example covers one calendar year. Pick five instruments and a period using information available at the start. Write down why you picked them before looking at results. At least 63 open sessions are required. The configured cost profile spans 1 October 2024 through 14 December 2026. It is a model with a limited date range. Check its assumptions against your own tariff before interpreting money figures.

The first run downloads software dependencies. The command creates `private\nse-five\prices` and three CSV templates with the correct headers. Calendar dates are prefilled, including weekends. Existing files are preserved on repeat init. Edit an existing calendar yourself if the range changes. The Python equivalent for any platform is `uv run --locked python -m src.data.five` followed by the same arguments. No Make, Node.js, C++ compiler, cloud account or API key is needed for this run.

## 2. Supply permitted files

Only use data you are allowed to download and process locally. Review the provider's terms. The [NSE reports archive](https://www.nseindia.com/all-reports) lists **CM-UDiFF Common Bhavcopy Final (zip)**. Check dated issuer notices and [NSE corporate actions](https://www.nseindia.com/companies-listing/corporate-filings-actions) against your records. The software does no scraping. Keep the originals and the sources for timestamps and symbol changes. Stop if the history cannot be verified.

Use comma-separated UTF-8 files. Preserve leading zeros and explicit time offsets. Keep spreadsheet auto-formatting off. Dates use YYYY-MM-DD except where specified.

| Location under `private\nse-five` | Required input |
| --- | --- |
| `prices\` | One non-overlapping set of CSVs or ZIPs with raw daily equity prices. A file per trading day or a file per stock works. |
| `calendar.csv` | `session,close_ist,available_at` |
| `instruments.csv` | `instrument_id,symbol,series,valid_from,valid_to` |
| `actions.csv` | `action_id,instrument_id,kind,ex_date,known_at,numerator,denominator,cash_inr` |

**Prices.** Use one of these header sets per file. Order, case, surrounding spaces and extra columns are tolerated. Do not include a ZIP and its extracted copy together. Each file or archive is limited to 64 MiB of CSV content.

```text
TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol
Date,Symbol,Series,Open,High,Low,Close,Volume
session,symbol,series,open,high,low,close,volume
```

Use ISO dates or English dates such as `02-Jan-2025`. Supply raw OHLC in rupees and volume in whole shares. Quote numbers containing thousands separators. Do not substitute adjusted prices, last traded price, turnover, or deliverable quantity. The converter keeps only the specified EQ names. For each open session it requires exactly one row per instrument. Resolve duplicates, gaps and inactive symbols at source. Never forward-fill a missing price.

**Calendar.** For each open date use the actual close in India time as HH:MM and an offset-aware timestamp for when the full input was available. For a closed date use `CLOSED` and leave the last column empty. Verify special sessions and holidays independently. A closing time alone does not establish when the file became available. The current simulation treats publication more than two hours after close as stale and refuses that study. Preserve the true time even when that means the source is unsuitable.

**Instruments.** Use five stable identifiers, with a row per inclusive range of each trading symbol. Use `EQ` for the series. Keep the identifier unchanged across renames and make the ranges contiguous. All five must be represented every session. This restricts coverage and can introduce survivorship bias.

**Actions.** Use unique IDs and the actual publication instant when terms were knowable. A split uses new shares over old, a bonus uses additional shares over existing, and a dividend uses rupees per share with both ratio fields empty. Leave cash empty on share events. Verify header-only files really mean no events. Include the previous trading session for any action on the first date. Multiple actions per name on one date, unsupported restructurings and unresolved fractional entitlements require separate review. Never delete an event to force a run.

These fictional fragments illustrate the formats. Their times have no authority for real data.

```csv
session,close_ist,available_at
2025-01-03,15:30,2025-01-03T16:30:00+05:30
2025-01-04,CLOSED,
```

```csv
instrument_id,symbol,series,valid_from,valid_to
LAB1,ALPHA,EQ,2025-01-01,2025-12-31
```

```csv
action_id,instrument_id,kind,ex_date,known_at,numerator,denominator,cash_inr
A1,LAB1,SPLIT,2025-02-03,2025-01-20T12:00:00+05:30,2,1,
A2,LAB1,BONUS,2025-03-03,2025-02-18T09:00:00Z,1,2,
A3,LAB1,DIVIDEND,2025-04-01,2025-03-17T09:00:00Z,,,2.50
```

## 3. Run validation first

After verifying corporate actions, run this command from the repository root.

```powershell
.\research.cmd run --actions-checked
```

Do not first inspect the prices, open the dashboard on these data, run paper replay or run a full backtest. Automated integrity checks read the input to validate it. The trading simulation sees only training and validation sessions. The last roughly 20% is withheld. The program seals the converted rows, calendar, symbols and actions under `artifacts\datasets`. Keep the original exports separately. The manifest hashes the converted input. Both `private` and `artifacts` are Git-ignored. Do not force-add them or publish the reports.

Keep the registry, dataset folders and exact checkout together. A registry cannot detect viewing data elsewhere, overlapping periods in changed data, or deleting local history. If you already examined a period, treat it as development data. Never reset the registry to manufacture a fresh test.

## 4. Interpret the output

Read the **1x** row first. It compares simulated net profit or loss in rupees for both arms starting with ₹1,00,000. Positive excess means the strategy ended ahead. Both arms can lose money. Fees are already deducted. Compare 0x and 2x to see whether the conclusion depends on cost assumptions, then check the extra-session delay. A reversal is a warning about timing. An inconclusive result needs a fill and risk review.

The printed path points to `artifacts\datasets\reports\<hash>.json`. For a hand check, start with `folds[0].runs["1"]`. Match the strategy and benchmark hashes to `artifacts\datasets\runs\<hash>.json`. Check the signal date precedes the fill, multiply quantity by fill price in paise, add buy fees or subtract sell fees and reconcile the journal, unsettled cash and final marked holdings. Repeat for a sell and any action. Cross-check charges against an applicable contract note if available.

These are four independent blocks with fresh starting positions. Open holdings are marked at each block end without forced exit costs. Five names are a small sample. Neither the selected universe nor a positive validation result establishes a profitable strategy. Read the [research protocol](research.md) before deciding whether to spend the single-use final test. Forward paper trading on new daily observations remains a separate future step.
