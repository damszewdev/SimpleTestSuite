.PHONY: install install-qt dev test run demo build appimage appimage-test qt-appimage gpui-kit-appimage backend android-apk clean

install:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev]"

install-qt:
	.venv/bin/pip install -e ".[dev,qt]"

test:
	PYTHONPATH=src .venv/bin/python -m pytest -q

run:
	PYTHONPATH=src .venv/bin/python -m simpletestsuite serve --open

demo:
	PYTHONPATH=src .venv/bin/python -m simpletestsuite demo --force

build:
	.venv/bin/python -m build

backend:
	./scripts/build-backend.sh

appimage:
	./scripts/build-nsh-appimage.sh

appimage-test:
	./scripts/smoke-test-nsh-appimage.sh dist-nsh/SimpleTestSuite-$$(uname -m).AppImage

qt-appimage:
	./scripts/build-qt-appimage.sh

gpui-kit-appimage:
	./scripts/build-gpui-kit-appimage.sh

android-apk:
	./scripts/build-android-apk.sh

clean:
	rm -rf build dist dist-nsh dist-qt dist-gpui-kit AppDir .pytest_cache src/*.egg-info desktop/.nsh desktop/target
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
