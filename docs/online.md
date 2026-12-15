# Unigent in your browser · SIMULATED

## First run without an account token

1. Open [Unigent in GitHub Codespaces](https://codespaces.new/Harsh-9110/Unigent/tree/phase-8a-online). Confirm the repository, branch `phase-8a-online` and personal billing owner. Select the smallest available machine. Check the [included usage and spending controls](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces) first. Cancel if GitHub requires paid use you do not want.
2. Choose **Create codespace**. In the browser editor, select **Terminal → New Terminal**. Type the following command in the terminal.

```bash
bash online.sh
```

The launcher installs uv inside the workspace if missing and uses the locked dependencies with Python 3.12. Nothing needs installing on your computer. There is no web server, forwarded port, account login to INDmoney or broker token in this first run.

The first result replays a ₹1,00,000 paper account through 71 fictional daily sessions, then checks that its journal and balances agree on restart. The second result runs a separate seeded study, compares strategy and benchmark at three cost levels and keeps the final period locked. Treat the two as separate experiments. Repeating the same command reopens the paper account. It does not add another 71 sessions. The practice files are under `artifacts/online-practice`.

**When finished**, use [Your codespaces](https://github.com/codespaces) → **… → Stop codespace**. Resume that same workspace for the next session. Closing a tab can leave compute running. Stored work can still count towards usage. [Inactive codespaces can be deleted](https://docs.github.com/en/codespaces/troubleshooting/troubleshooting-included-usage). This is an interactive session with no unattended trading or daily job. Preserve permitted research evidence, including the complete registry and matching code revision, in private storage before deletion. Losing the registry does not make previously viewed sessions unseen.

## Optional private INDstocks check

INDmoney [describes backtesting](https://www.indmoney.com/algo-trading). I could not verify express permission for processing a token in a third-party cloud workspace, retaining market data there or running private forward paper trading. Check the current agreement and obtain clarification from support before using the relevant option. Suggested message for the account holder follows.

> May I use the INDstocks historical daily NSE API in my personal, unshared GitHub Codespace, retain normalized daily bars privately there for backtesting and simulate trades for myself with virtual funds? Are the daily prices raw or adjusted for splits, bonuses or dividends? Do you publish the time at which the completed daily candle was available?

Keep using practice mode while that is unresolved. The [public demonstration](https://demo.unigent.me) always uses synthetic data. Never put credentials in chat, screenshots, environment files, a GitHub issue, Actions, a shared terminal or the public demo.

After confirming private cloud use, review the exact branch and its code before handling any account token. Use your own unshared Codespace without untrusted extensions or agents. Run the following command.

```bash
bash online.sh check
```

Confirm with `YES` only if allowed. At the **hidden token prompt** enter a fresh token from the [INDstocks dashboard](https://www.indstocks.com/app/api-trading/access-tokens). Leave the optional postback URL blank. No static IP setup is needed for historical reads. The token can have broader account access than this program uses. It is processed inside the cloud machine. Enter it only at the hidden prompt, never in a shell command. If exposed, revoke it at the broker.

The check requests the prior 14 calendar days for the example cash code `NSE_3045`. It validates the daily response and prints only a count. It does not write the token, broker response or prices to a file. An unsuccessful response stops the command. A successful count checks connectivity, not data completeness. No synthetic fallback is used. Authentication expires and requires a new token as described in the [broker FAQ](https://api-docs.indstocks.com/faq/).

## Private five-stock validation

Only proceed with permission to store prices in this workspace and evidence of raw OHLC, historical identity, publication times and corporate actions. Pick an unseen development sample before accessing prices. This example prepares a calendar of blank dates for 2025.

```bash
bash online.sh init 2025-01-01 2025-12-31
```

Use the browser editor to fill the three files in `private/indstocks`. The templates preserve existing files. The [file guide](nse_windows.md#2-supply-permitted-files) describes headers, sessions and actions. This online path fetches the prices itself. Leave the prices directory empty.

| File | Evidence required |
| --- | --- |
| `calendar.csv` | Every calendar date. Enter the actual close and independently verified publication timestamp on open dates. Mark closures explicitly. A candle timestamp is not evidence of publication. |
| `instruments.csv` | Exactly five distinct NSE EQ names throughout, with the ISIN as `instrument_id` and dated symbol ranges. The last symbol and ISIN must still match the current instrument master. Unsupported reorganizations or changed ISINs need separate reconciliation. |
| `actions.csv` | Verified splits, bonuses and dividends using the same ISINs. A header alone means you verified there were no applicable actions. |

Choose 63 or more completed trading sessions in at most 365 calendar days within the modeled charge period. The current cost model is a Zerodha delivery example. It does not reproduce an INDmoney contract note. The adapter checks the ISIN and symbol against the current master, then requires every expected daily observation for every stock. Current membership introduces survivorship risk. The calendar must be independent of the downloaded prices.

```bash
bash online.sh research
```

Review the consent message before entering a hidden token. The original response stays in memory. The converted private CSV bundle, Parquet files, experiment registry, validation report and simulated traces are stored under `artifacts/datasets`. The existing CSV pipeline identifies the converted bundle as `private_csv`. Keep the source and permission records independently. Both private directories are Git-ignored. Never force-add them. The printed comparison covers four walk-forward windows. This command does not run the final test or a full historical replay on the private dataset.

## Boundaries

The [broker authentication guide](https://api-docs.indstocks.com/Users/) distinguishes read operations from order placement. The connector allows only HTTPS GET requests to the [equity master](https://api-docs.indstocks.com/instruments/) and [daily historical prices](https://api-docs.indstocks.com/historicalData/). It refuses redirects and unattended token entry. It has no order, funds or account endpoints. The clock is read only by the external adapter to exclude today. The simulation runs from recorded events.

The broker has no test sandbox. Tests use fictional responses. The online launcher runs in the browser terminal. It does not publish the private React dashboard or connect the public site to your account.
