from io import BytesIO
from zipfile import ZipFile

import pytest

from atlas.documents.validator import (
    DocumentValidationError,
    DocumentValidator,
)


@pytest.fixture
def validator():
    return DocumentValidator(max_size_bytes=1024)


def test_accepts_valid_pdf_header(validator):
    content = b"%PDF-1.7\nAtlas test document"

    extension, size = validator.validate(
        BytesIO(content),
        "manual.pdf",
    )

    assert extension == ".pdf"
    assert size == len(content)


def test_rejects_invalid_pdf_content(validator):
    with pytest.raises(DocumentValidationError):
        validator.validate(
            BytesIO(b"This is not a PDF"),
            "manual.pdf",
        )


def test_accepts_valid_docx_structure(validator):
    buffer = BytesIO()

    with ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            "<Types></Types>",
        )
        archive.writestr(
            "word/document.xml",
            "<document></document>",
        )

    buffer.seek(0)

    extension, size = validator.validate(buffer, "manual.docx")

    assert extension == ".docx"
    assert size > 0


def test_rejects_invalid_docx(validator):
    with pytest.raises(DocumentValidationError):
        validator.validate(
            BytesIO(b"not a zip archive"),
            "manual.docx",
        )


def test_accepts_valid_txt(validator):
    content = "Atlas maintenance manual".encode("utf-8")

    extension, size = validator.validate(
        BytesIO(content),
        "manual.txt",
    )

    assert extension == ".txt"
    assert size == len(content)


def test_rejects_invalid_utf8_txt(validator):
    with pytest.raises(DocumentValidationError):
        validator.validate(
            BytesIO(b"\xff\xfe\xfa"),
            "manual.txt",
        )


def test_rejects_unsupported_extension(validator):
    with pytest.raises(DocumentValidationError):
        validator.validate(
            BytesIO(b"some content"),
            "manual.exe",
        )


def test_rejects_empty_file(validator):
    with pytest.raises(DocumentValidationError):
        validator.validate(
            BytesIO(b""),
            "manual.pdf",
        )


def test_rejects_oversized_file(validator):
    with pytest.raises(DocumentValidationError):
        validator.validate(
            BytesIO(b"A" * 1025),
            "manual.txt",
        )
