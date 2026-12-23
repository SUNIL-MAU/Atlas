import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(frozen=True)
class StoredFile:
    storage_path: str
    checksum: str
    size_bytes: int


class LocalStorage:
    def __init__(
        self,
        storage_dir: str | Path,
        chunk_size_bytes: int = 1024 * 1024,
    ) -> None:
        if chunk_size_bytes <= 0:
            raise ValueError("chunk_size_bytes must be greater than zero")

        self.root = Path(storage_dir)
        self.chunk_size_bytes = chunk_size_bytes

    def save(
        self,
        source: BinaryIO,
        extension: str,
    ) -> StoredFile:
        extension = extension.lower()

        if extension and not re.fullmatch(r"\.[a-z0-9]{1,10}", extension):
            raise ValueError("Invalid file extension")

        self.root.mkdir(parents=True, exist_ok=True)

        file_id = uuid.uuid4().hex
        filename = f"{file_id}{extension}"

        temporary_path = self.root / f".{file_id}.part"
        destination_path = self.root / filename

        hasher = hashlib.sha256()
        total_bytes = 0

        try:
            with temporary_path.open("xb") as destination:
                while True:
                    chunk = source.read(self.chunk_size_bytes)

                    if not chunk:
                        break

                    if not isinstance(chunk, bytes):
                        raise TypeError("Source must return bytes")

                    destination.write(chunk)
                    hasher.update(chunk)
                    total_bytes += len(chunk)

            temporary_path.replace(destination_path)

        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

        return StoredFile(
            storage_path=filename,
            checksum=hasher.hexdigest(),
            size_bytes=total_bytes,
        )
