from __future__ import annotations

import pytest

from simpletestsuite.cli import build_parser


def test_cli_does_not_expose_the_qt_frontend():
    parser = build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["qt"])
    # Headless commands remain part of the CLI.
    assert parser.parse_args(["serve"]).func.__name__ == "cmd_serve"
    assert parser.parse_args(["init"]).func.__name__ == "cmd_init"
