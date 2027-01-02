"""Provision the single local workspace without printing or replacing its key."""

import os
import secrets
from pathlib import Path

WORKSPACE = Path("uploads")


def initialize(root: Path) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = root / "workspace.key"
    try:
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(secrets.token_hex(32))


def authorized(root: Path, token: str) -> bool:
    try:
        expected = (root / "workspace.key").read_bytes()
    except OSError:
        return False
    return len(expected) == 64 and secrets.compare_digest(expected, token.encode())


if __name__ == "__main__":
    initialize(WORKSPACE)
