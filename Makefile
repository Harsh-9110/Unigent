UV ?= uv
RUN = $(UV) run --locked
CLI = $(RUN) python -m src.data
SEED ?= 42
INPUT ?=
STORE ?= artifacts/datasets
STRATEGY ?= ma
CONFIG ?= configs/simulation.toml
COST ?= 1
RESEARCH_SEED ?= 314159
export INPUT STORE SEED STRATEGY CONFIG COST RESEARCH_SEED

.PHONY: setup check ingest backtest dev research final
setup:
	$(UV) sync --locked
	npm --prefix web ci --no-fund --no-audit

check:
	$(RUN) ruff format --check .
	$(RUN) ruff check .
	$(RUN) mypy src tests benchmarks tools
	$(RUN) pytest -q
	npm --prefix web run check

ingest:
	$(CLI) ingest --store "$$STORE" --input "$$INPUT" --seed "$$SEED"

inspect:
	$(CLI) inspect --store "$$STORE" --input "$$INPUT" --seed "$$SEED"

backtest:
	$(CLI) backtest --store "$$STORE" --input "$$INPUT" --seed "$$SEED" --strategy "$$STRATEGY" --config "$$CONFIG" --cost "$$COST"

research final:
	$(CLI) $@ --store "$$STORE" --input "$$INPUT" --seed "$$RESEARCH_SEED" --config "$$CONFIG"

ACTION ?= run
RUN_ID ?= demo
RISK ?= configs/risk.toml
export ACTION RUN_ID RISK COUNT COMMAND_ID AT
.PHONY: paper
paper:
	$(RUN) python -m src.paper "$$ACTION" --run-id "$$RUN_ID" --store "$$STORE" --input "$$INPUT" --seed "$$SEED" --strategy "$$STRATEGY" --config "$$CONFIG" --risk "$$RISK" --count "$$COUNT" --command-id "$$COMMAND_ID" --at "$$AT"

.PHONY: inspect dashboard build demo e2e
build:
	npm --prefix web run build

DEMO_MODE ?= 0
export DEMO_MODE
dev dashboard: $(if $(filter 0 no false off,$(DEMO_MODE)),build,demo)
	$(RUN) uvicorn src.api.app:local --factory --host 127.0.0.1 --port 8000

demo: export DEMO_MODE=1
demo:
	npm --prefix web run demo
	$(RUN) python -m src.api.demo

e2e: build demo
	npm --prefix web test

LOB_FLAGS = -std=c++20 -O3 -DNDEBUG -Wall -Wextra -Wpedantic -Werror
.PHONY: lob
lob: artifacts/bin/lob

artifacts/bin/lob: native/lob/main.cpp native/lob/book.hpp native/lob/measure.hpp Makefile
	mkdir -p artifacts/bin
	$(CXX) $(LOB_FLAGS) $< -o $@

.PHONY: bench-lob verify-lob
LOB_COUNT ?= 100000
LOB_SEEDS ?= 101 202 303 404 505
bench-lob verify-lob:
	$(MAKE) -B lob
	$(RUN) python -m benchmarks.lob --count $(LOB_COUNT) --seeds $(LOB_SEEDS) --compiler "$(CXX)" --flags "$(LOB_FLAGS)" $(if $(filter verify-lob,$@),--verify-only,)

.PHONY: audit-history
audit-history:
	$(RUN) python tools/audit_history.py
