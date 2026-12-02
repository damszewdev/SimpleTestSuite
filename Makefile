.PHONY: install dev test run demo build clean

install:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev]"

test:
	PYTHONPATH=src .venv/bin/python -m pytest -q

run:
	PYTHONPATH=src .venv/bin/python -m simpletestsuite serve --open

demo:
	PYTHONPATH=src .venv/bin/python -m simpletestsuite demo --force

build:
	.venv/bin/python -m build

clean:
	rm -rf build dist .pytest_cache src/*.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
