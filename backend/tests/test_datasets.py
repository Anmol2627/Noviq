"""Storage invariants using synthetic sources and isolated workspaces."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from noviq import storage
from noviq.analytics.tabular import MAX_FILE_BYTES, DatasetValidationError
from noviq.datasets import DatasetService
from noviq.workspace import authorized, initialize

CSV = b"id,amount\r\n007,20\r\n008,\r\n"


def test_initialize_once(tmp_path: Path) -> None:
    root = tmp_path / "uploads"
    assert not authorized(root, "")
    initialize(root)
    token = (root / "workspace.key").read_text()
    initialize(root)
    assert authorized(root, token)
    assert not authorized(root, "wrong")
    (root / "workspace.key").write_bytes(b"")
    assert not authorized(root, "")


def test_reopen_original_and_delete_only_selected_copy(tmp_path: Path) -> None:
    service = DatasetService(tmp_path)
    first = service.create("csv", CSV)
    second = service.create("csv", CSV)
    assert first.id != second.id
    reopened = DatasetService(tmp_path)
    assert reopened.store.get(first.id) == first
    assert reopened.load(first.id).iloc[0, 0] == "007"
    assert reopened.store.source(first.id) == ("csv", None, CSV)
    assert reopened.store.delete(first.id)
    assert not service.store.delete(first.id)
    assert service.load(first.id) is None
    assert service.store.list_datasets() == [second]
    assert service.store.source(second.id) == ("csv", None, CSV)
    assert [p.name for p in tmp_path.iterdir()] == ["datasets.sqlite3"]


@pytest.mark.parametrize(
    ("format", "content", "sheet"),
    [
        ("../csv", CSV, None),
        ("csv", b"", None),
        ("csv", CSV, "Sheet1"),
        ("csv", b"a,b\n1\n", None),
        ("json", b"[]", None),
        ("xlsx", CSV, None),
        ("csv", b"x" * (MAX_FILE_BYTES + 1), None),
    ],
)
def test_reject_before_insert(
    tmp_path: Path, format: str, content: bytes, sheet: str | None
) -> None:
    service = DatasetService(tmp_path)
    with pytest.raises(DatasetValidationError):
        service.create(format, content, sheet)
    assert service.store.list_datasets() == []
    assert [p.name for p in tmp_path.iterdir()] == ["datasets.sqlite3"]


def test_quota_rollback_and_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(storage, "MAX_STORED_BYTES", len(CSV))
    service = DatasetService(tmp_path)
    first = service.create("csv", CSV)
    with pytest.raises(storage.WorkspaceFull):
        service.create("csv", CSV)
    assert service.store.list_datasets() == [first]
    assert service.store.delete(first.id)
    assert service.create("csv", CSV).byte_count == len(CSV)


def test_only_one_writer_can_claim_last_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(storage, "MAX_DATASETS", 1)
    services = [DatasetService(tmp_path) for _ in range(4)]

    def attempt(service: DatasetService) -> bool:
        try:
            service.create("csv", CSV)
        except storage.WorkspaceFull:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(attempt, services)) == 1
    assert len(services[0].store.list_datasets()) == 1
