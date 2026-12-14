# Synthetic limit order book

This experiment matches limit orders on one fictional instrument. It uses integer paise, whole shares and deterministic arrival order. Both implementations are standalone. Daily OHLCV bars cannot reconstruct historical queue position. Backtests and paper replay retain their existing daily execution rules.

## Reproduce the worked example

Use Python 3.12, uv, GNU Make and a C++20 compiler from the repository root. On Windows, use WSL2 with g++ and make installed. The matching code uses only standard libraries.

```sh
uv sync --locked
make lob
uv run --locked python -m src.lob < examples/book.txt > artifacts/python.txt
artifacts/bin/lob < examples/book.txt > artifacts/native.txt
diff -u artifacts/python.txt artifacts/native.txt
```

The [seven commands](../examples/book.txt) illustrate how a size increase changes priority.

| Step | Instruction | What happens |
| ---: | --- | --- |
| 1–3 | Sell 4 and 6 shares at ₹100.10, then 3 at ₹100.20 | IDs 1 and 2 queue at the best ask, ahead of ID 3. |
| 4 | Increase ID 1 to 5 shares | ID 2 moves ahead of ID 1. |
| 5 | Buy 8 at ₹100.10 | ID 4 takes all 6 from ID 2 and 2 from ID 1. ID 1 still offers 3. |
| 6 | Cancel ID 1 | Only the 3 shares at ₹100.20 remain. |
| 7 | Buy 5 at ₹100.20 | ID 5 takes 3 from ID 3 and rests a bid for 2. |

Expected trade and final state lines, omitting acknowledgements

```text
T 5 2 4 10010 6
T 5 1 4 10010 2
T 7 3 5 10020 3
S 7 B 10020 5 2
```

## Matching contract

These rules define the lab's synthetic venue. They make no claim about the rules of an actual exchange.

- One ASCII command per line. The one-based line number is the event sequence. Input sequence breaks ties. All numeric fields must fit signed 64-bit integers. IDs, prices and quantities must be positive. A malformed line fails the entire parse before execution.
- `A id B|S price qty` adds a buy or sell. A buy crosses asks at or below its limit, cheapest first. A sell crosses bids at or above its limit, highest first. At each price the oldest resting order fills first. Each match trades the smaller remaining quantity at the maker's price. A partially filled maker retains position. Any unfilled incoming shares join the tail at the limit price.
- `C id` cancels all remaining shares. IDs survive cancellation or completion in a used-ID set. Reusing an accepted ID for a new add returns DUPLICATE.
- `M id price qty` specifies the new **remaining** size. The side and ID stay fixed. A same-price reduction or unchanged size keeps queue position. Increasing size or changing price removes the old order, matches the replacement immediately and queues any remainder with new priority. Use cancel to remove the entire order. A zero-size modification returns INVALID and leaves the order unchanged.
- Invalid terms return INVALID. Changes or cancels on non-resting IDs return UNKNOWN. Rejections leave the queues unchanged. The protocol assumes an ordered input stream. Replaying a historical modification after intervening fills is a new instruction.
- The result starts with `R sequence status` per command followed by zero or more `T sequence maker_id taker_id price qty` records. Final `S sequence side price id qty` rows list bids then asks in matching order. Add `--audit` to either driver for snapshots after each command. An empty book has zero snapshot rows.

[Python](../src/lob/book.py) uses sorted price keys and an ordered dictionary per price. Inserting or removing a price can shift O(L) keys for L occupied levels. [C++20](../native/lob/book.hpp) uses ordered price maps, FIFO lists and a hash index into stable iterators. Finding or opening a level takes O(log L). Both use a direct lookup for cancellations and retain used IDs for the book lifetime. The CLI preloads the input and Python materialises the transcript. Bound the tape size for laptop use.

## Correctness evidence

```sh
uv run --locked pytest -q tests/unit/test_book.py tests/property/test_book_parity.py
make verify-lob
```

1. [Hand calculations](../tests/unit/test_book.py) cover both sides, sweeps, partial fills, queue changes, rejection atomicity, duplicate IDs and the maximum signed integer.
2. [An independent reference](../tests/property/test_book_parity.py) scans a plain arrival list for the best maker. For 32 seeds of 400 commands it checks Python's replies, trades and queues after every message. The native audit transcript must match that Python replay byte for byte. This includes invalid and unknown requests. A separate deep sweep starts with 5,000 orders at 50 prices, cancels and reprices subsets and fills 3,334 resting orders in a single command.
3. Five larger tapes compare every status and ordered trade plus each final book. Equality includes command index, maker, taker, execution price, size and sequence. The harness checks the actual bytes before timing and saves a failing input under `artifacts/lob/failure.txt` on a mismatch. The published SHA-256 values support independent reruns. The test suite also regenerates the first published tape and checks its hashes.

All 500,000 commands on the five benchmark tapes agreed, producing **157,209 identical trades**. These tests establish equality for the examined streams. They cannot prove equivalence for every possible input.

## Measured performance

Run `make bench-lob` to rebuild, verify and benchmark. Use `make bench-lob LOB_COUNT=5000 LOB_SEEDS="11 29"` for a quick smoke run. Results go to `artifacts/lob/results.json`. The [recorded measurement](../benchmarks/results.json) contains per-trial timings, operation counts, source fingerprint and input, trade and transcript hashes.

| Implementation | p50 ns | p95 ns | p99 ns | Commands/s |
| --- | ---: | ---: | ---: | ---: |
| Python | 1,115 | 2,374 | 3,840 | 504,112 |
| C++20 | 104 | 197 | 274 | 7,242,661 |

The native implementation processed **14.37×** as many commands per second in aggregate. Throughput varied across trials, particularly for the compiled implementation. The range matters when interpreting this shared-machine run.

| Seed | Commands | Trades | Resting orders at end | Python commands/s | C++20 commands/s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 101 | 100,000 | 31,567 | 6 | 493,754 | 8,895,467 |
| 202 | 100,000 | 31,406 | 2 | 501,737 | 8,930,991 |
| 303 | 100,000 | 31,171 | 3 | 557,285 | 7,186,275 |
| 404 | 100,000 | 31,352 | 8 | 499,355 | 5,092,654 |
| 505 | 100,000 | 31,713 | 11 | 475,500 | 7,665,647 |

### Method

- The environment reported an Intel Xeon Platinum 8573C, nine visible logical CPUs, Linux 6.18.64 x86-64 and about 9.7 GiB of visible RAM. The single-threaded workers inherited affinity to logical CPU 0. No exclusive core, fixed frequency or isolation from other workloads was guaranteed.
- CPython 3.12.16 used normal garbage collection. GCC 14.2.0 used `-std=c++20 -O3 -DNDEBUG -Wall -Wextra -Wpedantic -Werror`. The measured executable used no sanitizers.
- The [seeded generator](../benchmarks/workload.py) samples integer prices uniformly from 9,975 to 10,025 paise and sizes from 1 to 100 shares. Adds choose either side uniformly. Requested weights are 55% add, 25% cancel and 20% modify, forcing an add on an empty book. Cancels and changes select a live ID uniformly. Half the modifications explicitly retain price. Python tracks live IDs offline before either timed run. Both sides consume exactly the same frozen bytes. Observed counts were 280,323 adds, 121,551 cancels and 98,126 modifications.
- The [runner](../benchmarks/lob.py) first verifies all tapes. It then starts a separate worker for each implementation and seed, alternating which language runs first. Each worker parses once and performs a full untimed warm-up, a batch pass and a latency pass. Each pass starts empty. All three trade counts must match the verified transcript.
- [Python](../benchmarks/worker.py) uses perf_counter_ns and [C++](../native/lob/measure.hpp) uses steady_clock with durations converted to nanoseconds. The latency pass times one apply call including reply construction. Counting trades, destroying the reply and recording samples occur outside that interval. Reported percentiles are nearest ranks, ceil(p × N), over 500,000 samples per implementation. Clock overhead remains in the measurements.
- The batch pass uses one timer pair around the loop, including trade counting and disposal of each reply. Throughput is total commands divided by summed batch duration. Generation, parsing, process startup, final book destruction, verification, I/O and formatting are outside this timing. CPU scheduling and allocation can still affect it.

This is an in-memory matching benchmark with generally shallow books and a narrow price range. It excludes network, broker, persistence, risk, ledger and dashboard costs. No inference about exchange latency, queue position on real markets or profitability follows from it.
