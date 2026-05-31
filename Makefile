PYTHON ?= python
export PYTHONPATH := src

.PHONY: help test lint fmt ingest serve clean

help:
	@echo "JobPilot — available targets:"
	@echo "  make test    Run the unit test suite (stdlib unittest, no deps)"
	@echo "  make lint    Run ruff static analysis"
	@echo "  make fmt     Format with black + ruff --fix"
	@echo "  make ingest  Run an offline ingestion pass and print the report"
	@echo "  make serve   Start the HTTP API on :8080"
	@echo "  make clean   Remove caches"

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	ruff check src tests

fmt:
	black src tests
	ruff check --fix src tests

ingest:
	$(PYTHON) -m jobpilot.cli ingest

serve:
	$(PYTHON) -m jobpilot.cli serve --port 8080

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	rm -rf .ruff_cache .mypy_cache .pytest_cache
