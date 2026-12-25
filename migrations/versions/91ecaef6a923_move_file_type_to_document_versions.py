"""move file type to document versions

Revision ID: 91ecaef6a923
Revises: d772d9302e21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "91ecaef6a923"
down_revision: str | Sequence[str] | None = "d772d9302e21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Add the new column as nullable temporarily.
    op.add_column(
        "document_versions",
        sa.Column("file_type", sa.String(length=10), nullable=True),
    )

    # 2. Copy the existing file type from each parent document.
    op.execute(
        """
        UPDATE document_versions AS dv
        SET file_type = d.file_type
        FROM documents AS d
        WHERE dv.document_id = d.id
        """
    )

    # 3. Make the new column mandatory.
    op.alter_column(
        "document_versions",
        "file_type",
        existing_type=sa.String(length=10),
        nullable=False,
    )

    # 4. Restrict supported file types.
    op.create_check_constraint(
        "valid_document_version_file_type",
        "document_versions",
        "file_type IN ('pdf', 'docx', 'txt')",
    )

    # 5. Remove the old column only after copying its data.
    op.drop_column("documents", "file_type")


def downgrade() -> None:
    # 1. Restore the old document-level column.
    op.add_column(
        "documents",
        sa.Column("file_type", sa.String(length=20), nullable=True),
    )

    # 2. Restore file type using the earliest version of each document.
    op.execute(
        """
        UPDATE documents AS d
        SET file_type = (
            SELECT dv.file_type
            FROM document_versions AS dv
            WHERE dv.document_id = d.id
            ORDER BY dv.version_number ASC
            LIMIT 1
        )
        """
    )

    # 3. Ensure the restored column is mandatory.
    op.alter_column(
        "documents",
        "file_type",
        existing_type=sa.String(length=20),
        nullable=False,
    )

    # 4. Remove the version-level constraint and column.
    op.drop_constraint(
        "valid_document_version_file_type",
        "document_versions",
        type_="check",
    )

    op.drop_column("document_versions", "file_type")
