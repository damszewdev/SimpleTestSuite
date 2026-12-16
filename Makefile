.PHONY: install install-qt dev test lint e2e run demo build qt-appimage kirigami-appimage kirigami-run backend android-apk clean

install:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev,server]"

install-qt:
	.venv/bin/pip install -e ".[dev,qt]"

test:
	PYTHONPATH=src .venv/bin/python -m pytest -q

lint:
	.venv/bin/ruff check src tests --select F,E9

e2e:
	PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_e2e_workflow.py

run:
	PYTHONPATH=src .venv/bin/python -m simpletestsuite serve --open

demo:
	PYTHONPATH=src .venv/bin/python -m simpletestsuite demo --force

build:
	.venv/bin/python -m build

backend:
	./scripts/build-backend.sh

qt-appimage:
	./scripts/build-qt-appimage.sh

kirigami-appimage:
	./scripts/build-kirigami-appimage.sh

kirigami-run:
	./scripts/run-kirigami.sh

android-apk:
	./scripts/build-android-apk.sh

clean:
	rm -rf build dist dist-nsh dist-qt dist-gpui-kit dist-kirigami AppDir .pytest_cache src/*.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
