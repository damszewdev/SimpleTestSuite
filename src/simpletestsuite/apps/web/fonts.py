"""Font choices for the template editor."""

from __future__ import annotations

import shutil
import subprocess

FALLBACK_FONTS = [
    "Libertinus Serif",
    "Libertinus Sans",
    "New Computer Modern",
    "DejaVu Serif",
    "DejaVu Sans",
    "DejaVu Sans Mono",
    "Liberation Serif",
    "Liberation Sans",
    "Noto Sans",
    "Noto Serif",
]


def available_fonts() -> list[str]:
    fonts: set[str] = set(FALLBACK_FONTS)
    fc_list = shutil.which("fc-list")
    if fc_list:
        try:
            output = subprocess.run(
                [fc_list, ":", "family"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            ).stdout
            for line in output.splitlines():
                for family in line.split(","):
                    family = family.strip()
                    if family and not family.startswith("."):
                        fonts.add(family)
        except (OSError, subprocess.SubprocessError):
            pass
    return sorted(fonts, key=str.casefold)
