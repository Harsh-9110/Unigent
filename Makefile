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

check:
	$(RUN) ruff format --check .
	$(RUN) ruff check .
	$(RUN) mypy src tests
	$(RUN) pytest -q

ingest:
	$(CLI) ingest --store "$$STORE" --input "$$INPUT" --seed "$$SEED"

dev:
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
