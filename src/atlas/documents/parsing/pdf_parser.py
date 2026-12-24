from pathlib import Path

import pymupdf

from atlas.documents.parsing.schemas import (
    ExtractedBlock,
    ExtractedDocument,
)


class PDFParser:
    def parse(self, file_path: Path) -> ExtractedDocument:
        blocks: list[ExtractedBlock] = []

        with pymupdf.open(file_path) as document:
            if document.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported")

            for page_index, page in enumerate(document):
                text = page.get_text("text").strip()

                if not text:
                    continue

                blocks.append(
                    ExtractedBlock(
                        block_type="paragraph",
                        text=text,
                        block_index=len(blocks),
                        page_number=page_index + 1,
                    )
                )

        return ExtractedDocument(
            filename=file_path.name,
            file_type="pdf",
            blocks=blocks,
        )
