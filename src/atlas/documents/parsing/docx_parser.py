from pathlib import Path

from docx import Document

from atlas.documents.parsing.schemas import (
    ExtractedBlock,
    ExtractedDocument,
)


class DOCXParser:
    def parse(self, file_path: Path) -> ExtractedDocument:
        document = Document(file_path)
        blocks: list[ExtractedBlock] = []

        for item in document.iter_inner_content():
            if item.__class__.__name__ == "Paragraph":
                text = item.text.strip()

                if text:
                    blocks.append(
                        ExtractedBlock(
                            block_type="paragraph",
                            text=text,
                            block_index=len(blocks),
                        )
                    )

            elif item.__class__.__name__ == "Table":
                rows = []

                for row in item.rows:
                    cells = [cell.text.strip() for cell in row.cells]

                    rows.append(" | ".join(cells))

                table_text = "\n".join(rows)

                if table_text.strip():
                    blocks.append(
                        ExtractedBlock(
                            block_type="table",
                            text=table_text,
                            block_index=len(blocks),
                        )
                    )

        return ExtractedDocument(
            filename=file_path.name,
            file_type="docx",
            blocks=blocks,
        )
