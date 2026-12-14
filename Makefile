UV ?= uv
RUN = $(UV) run --locked
CLI = $(RUN) python -m src.data
SEED ?= 42
INPUT ?=
STORE ?= artifacts/datasets
export INPUT STORE SEED

.PHONY: setup check ingest backtest dev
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
	$(CLI) backtest --store "$$STORE" --input "$$INPUT" --seed "$$SEED"
