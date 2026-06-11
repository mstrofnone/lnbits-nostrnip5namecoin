.PHONY: all format check test test-rpc clean

PYTHON ?= python3

all: format check test

format:
	@command -v ruff >/dev/null && ruff check . --fix || echo "ruff not installed; skipping"
	@command -v black >/dev/null && black . || echo "black not installed; skipping"

check:
	@command -v ruff >/dev/null && ruff check . || echo "ruff not installed; skipping"
	@command -v mypy >/dev/null && mypy . || echo "mypy not installed; skipping"

# Pure-Python unit tests. Do NOT require LNbits to be installed; we run them
# from inside `tests/` so pytest does not auto-collect the package
# `__init__.py` (which imports FastAPI/LNbits at module top).
test:
	cd tests && $(PYTHON) -m pytest -q --import-mode=importlib --confcutdir=. test_merge.py

# Optional: integration smoke test against a local namecoind. Reads RPC
# credentials from the standard datadir at
# ~/Library/Application Support/Namecoin/ (macOS).
test-rpc:
	$(PYTHON) scripts/smoke_rpc.py

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ tests/__pycache__
