# Project rules (read before every task)

Project: a quant research, backtesting and paper-trading lab for NSE cash equities.
Full requirements are in SPEC.md. The owner is a CSE student who may later use it with his own money, so correctness matters more than features.

## Hard rules
1. No live orders. No code path may reach a real broker order endpoint until the owner explicitly starts Phase 8.
2. Never fake results. No hard-coded metrics, stubbed tests, skipped assertions or placeholder charts presented as real. If something is incomplete, say so.
3. Never invent broker APIs, tax or charge rates, or exchange rules. Check official docs, or leave a clearly marked config value and tell me.
4. Money is Decimal or integer paise, never float. Timestamps are timezone-aware, stored in UTC, with the exchange calendar in Asia/Kolkata.
5. The engine never reads the wall clock or uses unseeded randomness. Same input, config and seed give byte-identical results.
6. A strategy can only see data available at the current simulated time.
7. Risk checks fail closed. If data is stale or state is unknown, reject the order.
8. No secrets or licensed market data in Git. Public demo uses synthetic data only.
9. Free and open-source only. Ask before adding any paid service or a heavy dependency. No Kafka, Kubernetes or microservices.

## How to work
- Do one phase at a time. Start with a short plan and list your assumptions.
- Write the tests for accounting, fills and risk before the implementation.
- Run `make check` (format, lint, type check, tests) and show the real output before saying a task is done.
- Keep modules small. The engine must not import anything from the API or web code.
- Commit in small steps with clear messages.
- End each phase with: what works, what does not, how to run it, and a plain-language explanation with one real-world analogy.
- Record design decisions in docs/decisions.md and progress in docs/progress.md.
