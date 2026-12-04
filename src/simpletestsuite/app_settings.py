"""Desktop preferences stored beside the database."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

FILE_NAME = "app-settings.json"

DEFAULT_GRADE_SCALE = [
    {"min": 0, "max": 50, "grade": "2"},
    {"min": 50, "max": 60, "grade": "3"},
    {"min": 60, "max": 70, "grade": "3.5"},
    {"min": 70, "max": 80, "grade": "4"},
    {"min": 80, "max": 90, "grade": "4.5"},
    {"min": 90, "max": 100, "grade": "5"},
]


@dataclass
class AppSettings:
    instructor: str = ""
    pass_threshold: float = 50.0
    grade_scale: list[dict] = field(default_factory=lambda: [dict(item) for item in DEFAULT_GRADE_SCALE])

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        scale = data.get("grade_scale")
        if not isinstance(scale, list) or not scale:
            scale = [dict(item) for item in DEFAULT_GRADE_SCALE]
        cleaned = []
        for row in scale:
            if not isinstance(row, dict):
                continue
            try:
                cleaned.append(
                    {
                        "min": float(row.get("min", 0)),
                        "max": float(row.get("max", 100)),
                        "grade": str(row.get("grade", "")),
                    }
                )
            except (TypeError, ValueError):
                continue
        return cls(
            instructor=str(data.get("instructor", "") or ""),
            pass_threshold=float(data.get("pass_threshold", 50) or 0),
            grade_scale=cleaned or [dict(item) for item in DEFAULT_GRADE_SCALE],
        )

    def as_dict(self) -> dict:
        return {
            "instructor": self.instructor,
            "pass_threshold": self.pass_threshold,
            "grade_scale": self.grade_scale,
        }

    def grade_for(self, percent: float) -> str:
        for row in self.grade_scale:
            if row["min"] <= percent < row["max"] or (
                row is self.grade_scale[-1] and percent >= row["min"]
            ):
                return row["grade"]
        return ""


def path_for(data_dir: Path) -> Path:
    return data_dir / FILE_NAME


def load(data_dir: Path) -> AppSettings:
    try:
        return AppSettings.from_dict(json.loads(path_for(data_dir).read_text()))
    except (OSError, ValueError):
        return AppSettings()


def save(data_dir: Path, settings: AppSettings) -> AppSettings:
    data_dir.mkdir(parents=True, exist_ok=True)
    destination = path_for(data_dir)
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(settings.as_dict(), ensure_ascii=False, indent=2))
    temporary.replace(destination)
    return settings
