VENV := .venv
PY := $(VENV)/bin/python

.PHONY: all setup run test

# `make all` is how we launch your submission. Add steps if you need them.
all: setup run

setup:
	python3 -m venv $(VENV)
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r requirements.txt

run:
	$(PY) -m app.main

test:
	$(PY) -m pytest -q
