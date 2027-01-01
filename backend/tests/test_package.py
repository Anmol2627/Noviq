"""Smoke tests for the installed Noviq package."""

import tomllib
from pathlib import Path

import noviq


def test_installed_version_matches_project() -> None:
    project_file = Path(__file__).resolve().parents[1] / "pyproject.toml"
    with project_file.open("rb") as config:
        project = tomllib.load(config)["project"]

    assert noviq.__version__ == project["version"]
