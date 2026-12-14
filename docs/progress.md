# Project progress

## 14 December 2026 · Design review

Read the full repository instructions and specification at `9765d27` and the five-page blueprint. Drafted [the architecture, contracts, ledger checks and 25 proposed tests](design.md). The owner subsequently delegated the [five design choices](decisions.md).

**Available now** — A paper design, a hand-calculated ledger example and the mapping from each release requirement to planned tests. Open `docs/design.md` in a Markdown viewer.

**Unavailable** — No application, data pipeline, executable tests, verified fee schedule or performance result exists. The repository contains no Makefile. Running `make check` exits with code 2.

```text
make: *** No rule to make target 'check'.  Stop.
```

**Next step** — Wait for the owner's Phase 1 prompt. When implementation is authorised, record independent worked examples and write failing accounting, fill and risk tests before implementing those behaviours.

**Analogy** — A pending card purchase reduces what you can spend. The hold becomes a real charge only when the purchase goes through. Counting the hold and the charge as two expenses would understate your balance. Order reservations work the same way.

## 14 December 2026 · Defaults selected

Recorded the five delegated decisions. Added T26 for execution timing sensitivity, bringing the plan to 26 tests. Checked the official NSE report format and Zerodha's published fee categories. No historical dataset was imported and no broker charges were implemented. Phase 1 has not started.
