import codecs
import zipfile
from pathlib import Path
from typing import BinaryIO


class DocumentValidationError(Exception):
    """Raised when an uploaded document fails validation."""


class DocumentValidator:
    ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

    def __init__(self, max_size_bytes: int) -> None:
        if max_size_bytes <= 0:
            raise ValueError("Maximum file size must be positive")

        self.max_size_bytes = max_size_bytes

    def validate(
        self,
        source: BinaryIO,
        filename: str,
    ) -> tuple[str, int]:
        extension = Path(filename).suffix.lower()

        if extension not in self.ALLOWED_EXTENSIONS:
            raise DocumentValidationError("Only PDF, DOCX and TXT files are supported")

        source.seek(0, 2)
        size_bytes = source.tell()
        source.seek(0)

        if size_bytes == 0:
            raise DocumentValidationError("Empty files are not allowed")

        if size_bytes > self.max_size_bytes:
            raise DocumentValidationError("File exceeds the maximum upload size")

        if extension == ".pdf":
            self._validate_pdf(source)

        elif extension == ".docx":
            self._validate_docx(source)

        elif extension == ".txt":
            self._validate_txt(source)

        source.seek(0)

        return extension, size_bytes

    @staticmethod
    def _validate_pdf(source: BinaryIO) -> None:
        header = source.read(8)
        source.seek(0)

        if not header.startswith(b"%PDF-"):
            raise DocumentValidationError("File content does not match PDF format")

    @staticmethod
    def _validate_docx(source: BinaryIO) -> None:
        source.seek(0)

        try:
            with zipfile.ZipFile(source) as archive:
                names = set(archive.namelist())

                required_files = {
                    "[Content_Types].xml",
                    "word/document.xml",
                }

                if not required_files.issubset(names):
                    raise DocumentValidationError("Invalid DOCX document structure")

                if archive.testzip() is not None:
                    raise DocumentValidationError("DOCX archive contains corrupted data")

        except zipfile.BadZipFile as exc:
            raise DocumentValidationError("File content does not match DOCX format") from exc

        finally:
            source.seek(0)

    @staticmethod
    def _validate_txt(source: BinaryIO) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")()

        try:
            while True:
                chunk = source.read(64 * 1024)

                if not chunk:
                    break

                decoder.decode(chunk)

            decoder.decode(b"", final=True)

        except UnicodeDecodeError as exc:
            raise DocumentValidationError("TXT files must contain valid UTF-8 text") from exc

        finally:
            source.seek(0)
