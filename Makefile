.PHONY: run test lint fmt check

PYTHON ?= ./venv/bin/python
PYTEST ?= ./venv/bin/pytest
RUFF ?= ./venv/bin/ruff
MYPY ?= ./venv/bin/mypy

run:
	$(PYTHON) app.py

test:
	$(PYTEST) tests/

lint:
	$(RUFF) check .
	$(MYPY) backend

fmt:
	$(RUFF) check --fix .
	$(RUFF) format .

check: lint test
