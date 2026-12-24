from pathlib import Path

from atlas.documents.parsing.schemas import (
    ExtractedBlock,
    ExtractedDocument,
)


class TXTParser:
    def parse(self, file_path: Path) -> ExtractedDocument:
        text = file_path.read_text(encoding="utf-8")

        blocks = []

        for _, paragraph in enumerate(text.split("\n\n")):
            paragraph = paragraph.strip()

            if not paragraph:
                continue

            blocks.append(
                ExtractedBlock(
                    block_type="paragraph",
                    text=paragraph,
                    block_index=len(blocks),
                )
            )

        return ExtractedDocument(
            filename=file_path.name,
            file_type="txt",
            blocks=blocks,
        )
