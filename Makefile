.PHONY: install dev test run demo build appimage appimage-test appimage-verify android-apk clean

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

appimage:
	./scripts/build-appimage.sh

appimage-test:
	./scripts/smoke-test-appimage.sh dist-appimage/SimpleTestSuite-$$(uname -m).AppImage

appimage-verify:
	./scripts/verify-appimage.sh

android-apk:
	./scripts/build-android-apk.sh

clean:
	rm -rf build dist dist-appimage AppDir .pytest_cache src/*.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
