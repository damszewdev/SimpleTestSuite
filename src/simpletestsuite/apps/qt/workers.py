"""Qt thread-pool tasks for blocking backend calls."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class Task(QRunnable):
    def __init__(self, work: Callable[[], Any]):
        super().__init__()
        self.work = work
        self.signals = _Signals()
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            self.signals.done.emit(self.work())
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self.signals.failed.emit(str(exc))


class Tasks:
    """Keeps the runnable and its signal object alive until it finishes."""

    def __init__(self) -> None:
        self.pool = QThreadPool.globalInstance()
        self._active: set[Task] = set()

    def run(
        self,
        work: Callable[[], Any],
        done: Callable[[Any], None],
        failed: Callable[[str], None],
    ) -> Task:
        task = Task(work)
        self._active.add(task)

        def finish(_: object | None = None, task: Task = task) -> None:
            self._active.discard(task)

        task.signals.done.connect(done)
        task.signals.done.connect(finish)
        task.signals.failed.connect(failed)
        task.signals.failed.connect(finish)
        self.pool.start(task)
        return task

    def wait(self, timeout_ms: int = 5000) -> bool:
        return self.pool.waitForDone(timeout_ms)
