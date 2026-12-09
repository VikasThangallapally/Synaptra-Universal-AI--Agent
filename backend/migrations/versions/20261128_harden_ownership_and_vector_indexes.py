"""Harden tenant ownership and add vector/search indexes.

Revision ID: ownership_vector
Revises: initial
"""
import re

from alembic import op
import sqlalchemy as sa


revision = "ownership_vector"
down_revision = "initial"
branch_labels = None
depends_on = None


def _validate_vector_support() -> None:
    connection = op.get_bind()
    server_version = int(
        connection.execute(sa.text("SHOW server_version_num")).scalar_one()
    )
    if server_version < 110000:
        raise RuntimeError("HNSW vector indexes require PostgreSQL 11 or later")

    extension = connection.execute(
        sa.text(
            """
            SELECT e.extversion, n.nspname
            FROM pg_extension e
            JOIN pg_namespace n ON n.oid = e.extnamespace
            WHERE e.extname = 'vector'
            """
        )
    ).one_or_none()
    if extension is None:
        raise RuntimeError("The pgvector extension is not available")

    version_match = re.match(r"^(\d+)\.(\d+)", extension.extversion)
    if version_match is None or tuple(map(int, version_match.groups())) < (0, 5):
        raise RuntimeError(
            "HNSW indexes require pgvector 0.5.0 or later; "
            f"the installed version is {extension.extversion}"
        )
    if extension.nspname not in {"public", "extensions"}:
        raise RuntimeError(
            "pgvector must be installed in public or extensions so the "
            "application search path can resolve its types and operator classes"
        )

    embedding_type = connection.execute(
        sa.text(
            """
            SELECT format_type(a.atttypid, a.atttypmod)
            FROM pg_attribute a
            JOIN pg_class c ON c.oid = a.attrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relname = 'document_chunks'
              AND a.attname = 'embedding'
              AND a.attnum > 0
              AND NOT a.attisdropped
            """
        )
    ).scalar_one_or_none()
    if embedding_type != "vector(1536)":
        raise RuntimeError(
            "Expected public.document_chunks.embedding to be vector(1536); "
            f"found {embedding_type or 'no embedding column'}"
        )


def _add_ownership_constraint(
    table: str,
    name: str,
    columns: str,
    referred_table: str,
    referred_columns: str,
    on_delete: str | None = None,
) -> None:
    delete_clause = f" ON DELETE {on_delete}" if on_delete else ""
    op.execute(
        sa.text(
            f"ALTER TABLE public.{table} "
            f"ADD CONSTRAINT {name} FOREIGN KEY ({columns}) "
            f"REFERENCES public.{referred_table} ({referred_columns})"
            f"{delete_clause} NOT VALID"
        )
    )
    op.execute(
        sa.text(
            f"ALTER TABLE public.{table} "
            f"VALIDATE CONSTRAINT {name}"
        )
    )


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS extensions")
    op.execute(
        "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions"
    )
    op.execute("SET LOCAL search_path TO public, extensions")
    _validate_vector_support()

    op.create_unique_constraint(
        "uq_conversations_id_user_id",
        "conversations",
        ["id", "user_id"],
        schema="public",
    )
    op.create_unique_constraint(
        "uq_documents_id_user_id",
        "documents",
        ["id", "user_id"],
        schema="public",
    )
    op.create_unique_constraint(
        "uq_agent_tasks_id_user_id",
        "agent_tasks",
        ["id", "user_id"],
        schema="public",
    )

    op.drop_constraint(
        "messages_conversation_id_fkey",
        "messages",
        type_="foreignkey",
        schema="public",
    )
    _add_ownership_constraint(
        "messages",
        "fk_messages_conversation_user",
        "conversation_id, user_id",
        "conversations",
        "id, user_id",
        on_delete="CASCADE",
    )

    op.drop_constraint(
        "document_chunks_document_id_fkey",
        "document_chunks",
        type_="foreignkey",
        schema="public",
    )
    _add_ownership_constraint(
        "document_chunks",
        "fk_document_chunks_document_user",
        "document_id, user_id",
        "documents",
        "id, user_id",
        on_delete="CASCADE",
    )

    _add_ownership_constraint(
        "agent_tasks",
        "fk_agent_tasks_conversation_user",
        "conversation_id, user_id",
        "conversations",
        "id, user_id",
    )
    _add_ownership_constraint(
        "tool_executions",
        "fk_tool_executions_task_user",
        "task_id, user_id",
        "agent_tasks",
        "id, user_id",
    )

    op.create_index(
        "ix_messages_conversation_created",
        "messages",
        ["conversation_id", "created_at"],
        schema="public",
    )
    op.create_index(
        "ix_chunks_user_document",
        "document_chunks",
        ["user_id", "document_id"],
        schema="public",
    )
    op.create_index(
        "ix_document_chunks_embedding_hnsw",
        "document_chunks",
        ["embedding"],
        schema="public",
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    raise RuntimeError(
        "This migration is forward-only. Restore from a verified backup "
        "instead of dropping tenant constraints or vector indexes."
    )
