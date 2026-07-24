"""tests/integration/core/test_object_storage.py — Phase 1 audit tapıntısı:
`archive_worker.py` real data yazmayan bir stub idi. `LocalFilesystemObjectStorage`
bunun HƏQİQİ, tam funksional (real disk I/O) referans implementasiyasıdır."""
import pytest

from radar_sistemi.app.core.object_storage import LocalFilesystemObjectStorage, ObjectKeyError


@pytest.fixture
def storage(tmp_path):
    return LocalFilesystemObjectStorage(str(tmp_path / "archive"))


def test_put_then_get_roundtrips_real_bytes(storage):
    uri = storage.put("archive/Violation/1.json", b'{"hello": "world"}')
    assert uri.startswith("file://")
    assert storage.get("archive/Violation/1.json") == b'{"hello": "world"}'


def test_exists_reflects_real_filesystem_state(storage):
    assert storage.exists("archive/Violation/1.json") is False
    storage.put("archive/Violation/1.json", b"data")
    assert storage.exists("archive/Violation/1.json") is True


def test_delete_is_idempotent(storage):
    storage.put("archive/Violation/1.json", b"data")
    storage.delete("archive/Violation/1.json")
    assert storage.exists("archive/Violation/1.json") is False
    storage.delete("archive/Violation/1.json")  # ikinci silmə XƏTA ATMAMALIDIR


def test_get_missing_key_raises_file_not_found(storage):
    with pytest.raises(FileNotFoundError):
        storage.get("does/not/exist.json")


@pytest.mark.parametrize("bad_key", [
    "../../etc/passwd",
    "/etc/passwd",
    "a/../../b",
])
def test_path_traversal_keys_are_rejected(storage, bad_key):
    with pytest.raises(ObjectKeyError):
        storage.put(bad_key, b"data")


def test_writes_stay_within_base_dir(storage, tmp_path):
    storage.put("archive/Violation/1.json", b"data")
    written = tmp_path / "archive" / "archive" / "Violation" / "1.json"
    assert written.exists()
    assert written.read_bytes() == b"data"
