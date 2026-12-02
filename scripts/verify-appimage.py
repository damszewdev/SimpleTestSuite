#!/usr/bin/env python3
"""End-to-end verification of a built SimpleTestSuite AppImage.

Runs the AppImage for every CLI step (init, demo, build, scan), then starts its
web server and checks the HTML, the stored scan image, manual correction and CSV.
The host-side rendering/filling uses the project's own test dependencies.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np

from simpletestsuite.services.omr import (
    MARKER_IDS,
    detect_markers,
    read_page,
    render_pdf_pages,
)

ROOT = Path(__file__).resolve().parents[1]


def run(app: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1")
    result = subprocess.run(
        [str(app), *args], capture_output=True, text=True, env=env, timeout=300
    )
    if result.returncode != 0:
        raise SystemExit(
            f"command failed: {app} {' '.join(args)}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(url: str, seconds: int = 40) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            pass
        time.sleep(1)
    raise SystemExit(f"server did not become ready at {url}")


def http(url: str, data: bytes | None = None) -> bytes:
    request = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise SystemExit(f"{url}: HTTP {response.status}")
        return response.read()


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: verify-appimage.py /path/to/SimpleTestSuite.AppImage")
    app = Path(sys.argv[1]).resolve()
    if not app.is_file():
        raise SystemExit(f"not found: {app}")

    data_dir = Path(tempfile.mkdtemp(prefix="sts-appimage-e2e-"))
    try:
        version = run(app, "--version").stdout.strip()
        print(f"AppImage version: {version}")
        run(app, "--data-dir", str(data_dir), "init")
        run(app, "--data-dir", str(data_dir), "demo")
        run(app, "--data-dir", str(data_dir), "build", "1")
        pdf = data_dir / "builds" / "session-1.pdf"
        assert pdf.is_file(), "PDF was not built"
        spec = json.loads((data_dir / "builds" / "session-1" / "spec.json").read_text())
        geometry = spec["geometry"]

        pages = render_pdf_pages(pdf, dpi=200)
        sheet = None
        code = None
        for page in pages:
            reading = read_page(page, geometry)
            if reading.copy_code:
                sheet, code = page, reading.copy_code
                break
        assert sheet is not None and code, "no answer sheet with QR found"

        gray = cv2.cvtColor(sheet, cv2.COLOR_BGR2GRAY)
        found = detect_markers(gray)
        ppm = sheet.shape[1] / geometry["page_mm"]["width"]
        by_id = {marker["id"]: marker for marker in geometry["markers"]}
        src = np.array(
            [[by_id[i]["x_mm"], by_id[i]["y_mm"]] for i in MARKER_IDS],
            dtype=np.float32,
        )
        dst = np.array([found[i] for i in MARKER_IDS], dtype=np.float32)
        homography = cv2.getPerspectiveTransform(src, dst)

        connection = sqlite3.connect(data_dir / "simpletestsuite.sqlite3")
        key = json.loads(
            connection.execute(
                "SELECT key_data FROM copies WHERE code = ?", (code,)
            ).fetchone()[0]
        )
        connection.close()
        correct = {
            question["number"]: question["correct"]
            for question in key["questions"]
        }
        filled = sheet.copy()
        for bubble in geometry["bubbles"]:
            if bubble["option"] in correct.get(bubble["question"] + 1, []):
                x, y = cv2.perspectiveTransform(
                    np.array([[[bubble["x_mm"], bubble["y_mm"]]]], dtype=np.float32),
                    homography,
                )[0, 0]
                cv2.circle(
                    filled,
                    (int(x), int(y)),
                    int(bubble["radius_mm"] * ppm * 0.78),
                    (0, 0, 0),
                    -1,
                )
        scan_path = data_dir / "filled.png"
        cv2.imwrite(str(scan_path), filled)
        run(app, "--data-dir", str(data_dir), "scan", "1", str(scan_path))

        connection = sqlite3.connect(data_dir / "simpletestsuite.sqlite3")
        score, max_score = connection.execute(
            "SELECT score, max_score FROM results WHERE copy_id = 1"
        ).fetchone()
        scans, with_image = connection.execute(
            "SELECT count(*), count(image_path) FROM scans WHERE session_id = 1"
        ).fetchone()
        scan_id = connection.execute(
            "SELECT id FROM scans WHERE session_id = 1 ORDER BY id LIMIT 1"
        ).fetchone()[0]
        session_count, result_count = connection.execute(
            "SELECT (SELECT count(*) FROM sessions), (SELECT count(*) FROM results)"
        ).fetchone()
        connection.close()
        assert score == max_score == 31.5, (score, max_score)
        assert scans == with_image == 1, (scans, with_image)
        assert session_count == 2, session_count
        assert result_count >= 4, result_count
        print(
            f"CLI build/scan: {score}/{max_score}, stored scan images: {with_image}; "
            f"demo sessions: {session_count}, demo results: {result_count}"
        )

        backup = data_dir / "backup.sqlite3"
        run(app, "--data-dir", str(data_dir), "backup", str(backup))
        assert backup.read_bytes()[:16] == b"SQLite format 3\x00"
        run(app, "--data-dir", str(data_dir), "restore", str(backup))
        print("CLI SQLite backup/restore: OK")

        port = free_port()
        env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1")
        server = subprocess.Popen(
            [str(app), "--data-dir", str(data_dir), "serve", "--port", str(port)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
        )
        try:
            wait_for(f"http://127.0.0.1:{port}/api/health")
            health = json.loads(http(f"http://127.0.0.1:{port}/api/health"))
            assert health["status"] == "ok"
            for path in (
                "/",
                "/questions",
                "/students",
                "/exams",
                "/sessions",
                "/templates",
                "/settings",
                "/sessions/1",
                "/sessions/1/results",
                "/sessions/1/copies/1",
                f"/sessions/1/scans/{scan_id}/image",
                "/static/app.css",
                "/api/questions",
                "/api/sessions/1/results",
                "/questions/export.csv",
                "/students/export.csv",
                "/questions/template.csv",
                "/students/template.csv",
                "/sessions/2",
                "/sessions/2/results",
                "/sessions/1/results.csv",
                "/templates/1/preview.png?target=test",
                "/templates/1/preview.png?target=answer",
            ):
                body = http(f"http://127.0.0.1:{port}{path}")
                assert body, path
            assert http(
                f"http://127.0.0.1:{port}/templates/1/preview.png?target=test"
            ).startswith(b"\x89PNG")
            print("web: dashboard, sections, exports, API, Typst previews, scan image: OK")

            form = []
            for question in key["questions"]:
                for option in question["correct"]:
                    form.append((f"q_{question['number']}", str(option)))
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}/sessions/1/copies/1/answers",
                data=urllib.parse.urlencode(form).encode(),
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                assert response.status == 200
            csv = http(f"http://127.0.0.1:{port}/sessions/1/results.csv").decode()
            assert "manual" in csv.splitlines()[0]
            connection = sqlite3.connect(data_dir / "simpletestsuite.sqlite3")
            manual = connection.execute(
                "SELECT manual FROM results WHERE copy_id = 1"
            ).fetchone()[0]
            connection.close()
            assert manual == 1
            print("web: manual correction and CSV manual flag: OK")
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()

        print("APPIMAGE E2E PASSED")
        return 0
    finally:
        shutil.rmtree(data_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
