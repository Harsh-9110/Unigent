# Publishing the SIMULATED demo

[Hosted build](https://demo.unigent.me) · [Demo script](demo_script.md) · [Local workspace](dashboard.md)

The public deployable is **one file**, `web/dist-demo/index.html`. The host needs no runtime, credentials, storage service or connection to a laptop. The [homepage](https://unigent.me) and [dashboard](https://demo.unigent.me) have separate DNS records. The [direct host link](https://unigent-simulated.unhurriedthyme256.chatgpt.site) serves the same file.

## Build on Windows

In PowerShell, start at the repository root with Python 3.12, uv, Node.js 24 and npm installed.

```powershell
uv sync --locked
npm --prefix web ci
$env:DEMO_MODE = "1"
npm --prefix web run demo
uv run --locked python -m src.api.demo
Get-FileHash .\web\dist-demo\index.html
Start-Process .\web\dist-demo\index.html
```

Stop if a command fails. For a preview over HTTP in the same shell, run `uv run --locked uvicorn src.api.app:local --factory --host 127.0.0.1 --port 8000`. Stop with Ctrl+C. Remove the variable with `Remove-Item Env:DEMO_MODE` before building the private dashboard.

## Release checklist

1. From a complete checkout, run `make setup`, `make check` and `make audit-history`. Review any unfamiliar paths or findings before publication. Follow the [browser setup](dashboard.md#read-only-demo-and-tests) and run `make e2e`.
2. Run `make demo`. The exporter uses a new temporary store, two seed-42 baselines and 1× costs. It ignores private input and store selections. The static entry embeds the engine reports and local assets with third-party notices. The page pins the inline script by hash and blocks outgoing connections. Do not use a host option that rewrites scripts.
3. Check that the output directory contains only `index.html`. Open it offline. Verify **Read-only**, **SIMULATED**, the order and fill for O592 and both columns under **Compare**. Use `DEMO_MODE=1 make dev` to test the local preview. Its API and OpenAPI paths should return 404. Unknown mode values abort startup.
4. Copy only the final HTML into the static host's empty publish directory. Never upload `web/dist`, the repository, environment files, input data, research logs or databases. Keep the prior working static version for rollback. A source push alone does not update the site.
5. In Namecheap Advanced DNS, `demo` is a CNAME for `custom-domains.chatgpt.site.` and the two verification TXT hosts are `_openai-site-verification.demo` and `_cf-custom-hostname.demo`. Use the current values supplied by the host. Keep the root A records, `www` and email settings unchanged. Verify the certificate and open the HTTPS URL before sharing it. Recheck both reports after publication. Roll back to the last reviewed HTML if either view fails.

## History review

`make audit-history` runs Git integrity checks and walks every tree reachable from fetched refs and available reflogs, including removed files. It scans unique blobs, commit metadata and paths with detect-secrets 1.5.0. Candidate values are kept out of the report and online verification is disabled. CI fetches full branch history. To include advertised pull-request refs in a separate review, use a fresh mirror.

```sh
git clone --mirror https://github.com/Harsh-9110/Unigent.git ../unigent-audit.git
audit_script="$PWD/tools/audit_history.py"
(cd ../unigent-audit.git && python3 "$audit_script")
```

The Phase 7 review found 79 npm integrity values and 16 benchmark digest fields. All 95 matched their specific checksum formats. The twelve CSV blobs are the four-file fictional example and eight malformed bars fixtures. The order-book input is synthetic and the benchmark JSON records timings and digests. Other flagged paths contain package metadata, TypeScript settings and the scanner's own LFS detection rule. No suspected credentials or licensed market feed was identified. The offline bundle includes open-source software and font licence notices.

The scanner reports suspicious data paths for human inspection. It cannot establish redistribution rights, identify every possible secret, or cover deleted remote objects, forks, uploaded release assets or untracked files. Inspect provenance before adding any dataset. If a credential appears, revoke it first and review history remediation separately.
