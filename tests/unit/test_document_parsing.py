import pymupdf
import pytest

from atlas.documents.parsing import DocumentParser


@pytest.fixture
def parser():
    return DocumentParser()


def test_parse_txt_document(parser, tmp_path):
    file_path = tmp_path / "manual.txt"

    file_path.write_text(
        "Boiler Maintenance\n\nInspect the pressure valve every 30 days.",
        encoding="utf-8",
    )

    result = parser.parse(file_path)

    assert result.file_type == "txt"
    assert len(result.blocks) == 2
    assert "pressure valve" in result.full_text


def test_parse_pdf_document(parser, tmp_path):
    file_path = tmp_path / "manual.pdf"

    document = pymupdf.open()

    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Boiler Maintenance Manual",
    )

    document.save(file_path)
    document.close()

    result = parser.parse(file_path)

    assert result.file_type == "pdf"
    assert len(result.blocks) == 1
    assert result.blocks[0].page_number == 1
    assert "Boiler Maintenance Manual" in result.full_text


def test_parse_docx_document(parser, tmp_path):
    from docx import Document

    file_path = tmp_path / "manual.docx"

    document = Document()

    document.add_heading(
        "Boiler Maintenance",
        level=1,
    )

    document.add_paragraph("Inspect the pressure valve every 30 days.")

    table = document.add_table(
        rows=1,
        cols=2,
    )

    table.rows[0].cells[0].text = "Component"
    table.rows[0].cells[1].text = "Frequency"

    document.save(file_path)

    result = parser.parse(file_path)

    assert result.file_type == "docx"
    assert len(result.blocks) == 3
    assert result.blocks[2].block_type == "table"
    assert "Component | Frequency" in result.full_text


def test_rejects_unsupported_format(parser, tmp_path):
    file_path = tmp_path / "manual.xlsx"
    file_path.write_text("test")

    with pytest.raises(ValueError, match="Unsupported"):
        parser.parse(file_path)


def test_rejects_missing_file(parser, tmp_path):
    file_path = tmp_path / "missing.pdf"

    with pytest.raises(FileNotFoundError):
        parser.parse(file_path)
