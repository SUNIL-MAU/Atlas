from pathlib import Path

from atlas.documents.parsing.docx_parser import DOCXParser
from atlas.documents.parsing.pdf_parser import PDFParser
from atlas.documents.parsing.schemas import ExtractedDocument
from atlas.documents.parsing.txt_parser import TXTParser


class DocumentParser:
    def __init__(self) -> None:
        self.parsers = {
            ".pdf": PDFParser(),
            ".docx": DOCXParser(),
            ".txt": TXTParser(),
        }

    def parse(self, file_path: Path) -> ExtractedDocument:
        extension = file_path.suffix.lower()

        parser = self.parsers.get(extension)

        if parser is None:
            raise ValueError(f"Unsupported document format: {extension}")

        if not file_path.is_file():
            raise FileNotFoundError(f"Document not found: {file_path}")

        return parser.parse(file_path)
