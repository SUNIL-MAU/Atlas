from dataclasses import dataclass
from typing import Literal

BlockType = Literal["paragraph", "table"]


@dataclass(frozen=True)
class ExtractedBlock:
    block_type: BlockType
    text: str
    block_index: int
    page_number: int | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    filename: str
    file_type: str
    blocks: list[ExtractedBlock]

    @property
    def full_text(self) -> str:
        return "\n\n".join(block.text for block in self.blocks if block.text.strip())
