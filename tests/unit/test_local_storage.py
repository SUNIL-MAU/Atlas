import hashlib
from io import BytesIO

import pytest

from atlas.storage.local import LocalStorage


def test_save_creates_directory_and_stores_file(tmp_path):
    storage_dir = tmp_path / "uploads"
    storage = LocalStorage(storage_dir)

    content = b"Atlas industrial maintenance manual"

    result = storage.save(BytesIO(content), ".pdf")

    saved_file = storage_dir / result.storage_path

    assert storage_dir.exists()
    assert saved_file.exists()
    assert saved_file.read_bytes() == content
    assert result.checksum == hashlib.sha256(content).hexdigest()
    assert result.size_bytes == len(content)


def test_save_generates_unique_paths_for_same_content(tmp_path):
    storage = LocalStorage(tmp_path)
    content = b"Same document content"

    first = storage.save(BytesIO(content), ".pdf")
    second = storage.save(BytesIO(content), ".pdf")

    assert first.storage_path != second.storage_path
    assert first.checksum == second.checksum


def test_save_processes_file_in_chunks(tmp_path):
    storage = LocalStorage(tmp_path, chunk_size_bytes=4)
    content = b"1234567890"

    result = storage.save(BytesIO(content), ".txt")

    saved_file = tmp_path / result.storage_path

    assert saved_file.read_bytes() == content
    assert result.size_bytes == 10
    assert result.checksum == hashlib.sha256(content).hexdigest()


def test_save_rejects_invalid_extension(tmp_path):
    storage = LocalStorage(tmp_path)

    with pytest.raises(ValueError, match="Invalid file extension"):
        storage.save(BytesIO(b"test"), "../pdf")

    assert list(tmp_path.iterdir()) == []
