import importlib.util
from pathlib import Path
import uuid

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateIndex

from app.database.connection import Base
from app.database.models import (
    AgentTask,
    Conversation,
    Document,
    DocumentChunk,
    Message,
    ToolExecution,
    User,
)


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "migrations"
    / "versions"
    / "20261128_harden_ownership_and_vector_indexes.py"
)


def _migration_module():
    spec = importlib.util.spec_from_file_location(
        "ownership_vector_migration",
        MIGRATION_PATH,
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _composite_foreign_keys(table):
    return {
        constraint.name: (
            tuple(column.name for column in constraint.columns),
            tuple(element.column.table.name for element in constraint.elements),
            tuple(element.column.name for element in constraint.elements),
        )
        for constraint in table.foreign_key_constraints
        if len(constraint.elements) > 1
    }


def test_composite_foreign_keys_enforce_owner_consistency():
    configure_mappers()
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        owner = User(full_name="Owner", email="owner@example.com", password_hash="hash")
        other = User(full_name="Other", email="other@example.com", password_hash="hash")
        session.add_all([owner, other])
        session.flush()
        conversation = Conversation(user_id=owner.id)
        document = Document(
            user_id=owner.id,
            filename="owner.txt",
            file_type=".txt",
            storage_path="owner.txt",
            file_size=5,
        )
        task = AgentTask(
            user_id=owner.id,
            agent_type="general",
            task_status="completed",
        )
        session.add_all([conversation, document, task])
        session.commit()

        invalid_message = Message(
            conversation_id=conversation.id,
            user_id=other.id,
            role="user",
            content="cross-user",
        )
        session.add(invalid_message)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        with pytest.raises(IntegrityError):
            session.execute(
                text(
                    """
                    INSERT INTO document_chunks
                        (id, document_id, user_id, chunk_text, chunk_index, embedding, metadata)
                    VALUES
                        (:id, :document_id, :user_id, 'cross-user', 0, '[]', '{}')
                    """
                ),
                {
                    "id": uuid.uuid4().hex,
                    "document_id": document.id.hex,
                    "user_id": other.id.hex,
                },
            )
        session.rollback()

        invalid_task = AgentTask(
            user_id=other.id,
            conversation_id=conversation.id,
            agent_type="general",
            task_status="completed",
        )
        session.add(invalid_task)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        invalid_execution = ToolExecution(
            user_id=other.id,
            task_id=task.id,
            tool_name="test",
            execution_status="completed",
        )
        session.add(invalid_execution)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        linked_task = AgentTask(
            user_id=owner.id,
            conversation_id=conversation.id,
            agent_type="general",
            task_status="completed",
        )
        session.add(linked_task)
        session.flush()
        execution = ToolExecution(
            user_id=owner.id,
            task_id=linked_task.id,
            tool_name="test",
            execution_status="completed",
        )
        session.add(execution)
        session.commit()

        session.delete(conversation)
        session.commit()
        session.refresh(linked_task)
        assert linked_task.conversation_id is None

        session.delete(linked_task)
        session.commit()
        session.refresh(execution)
        assert execution.task_id is None

    engine.dispose()


def test_models_declare_required_indexes_and_embedding_dimensions():
    assert DocumentChunk.__table__.c.embedding.type.dim == 1536

    message_indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in Message.__table__.indexes
    }
    chunk_indexes = {index.name: index for index in DocumentChunk.__table__.indexes}
    assert message_indexes["ix_messages_conversation_created"] == (
        "conversation_id",
        "created_at",
    )
    assert tuple(chunk_indexes["ix_chunks_user_document"].columns.keys()) == (
        "user_id",
        "document_id",
    )

    vector_index = chunk_indexes["ix_document_chunks_embedding_hnsw"]
    assert vector_index.dialect_options["postgresql"]["using"] == "hnsw"
    assert vector_index.dialect_options["postgresql"]["ops"] == {
        "embedding": "vector_cosine_ops"
    }
    compiled_index = str(
        CreateIndex(vector_index).compile(dialect=postgresql.dialect())
    )
    assert "USING hnsw" in compiled_index
    assert "vector_cosine_ops" in compiled_index


def test_models_declare_composite_owner_foreign_keys():
    expected = {
        Message.__table__.name: (
            "fk_messages_conversation_user",
            ("conversation_id", "user_id"),
            ("conversations", "conversations"),
            ("id", "user_id"),
        ),
        DocumentChunk.__table__.name: (
            "fk_document_chunks_document_user",
            ("document_id", "user_id"),
            ("documents", "documents"),
            ("id", "user_id"),
        ),
        AgentTask.__table__.name: (
            "fk_agent_tasks_conversation_user",
            ("conversation_id", "user_id"),
            ("conversations", "conversations"),
            ("id", "user_id"),
        ),
        ToolExecution.__table__.name: (
            "fk_tool_executions_task_user",
            ("task_id", "user_id"),
            ("agent_tasks", "agent_tasks"),
            ("id", "user_id"),
        ),
    }
    for table_name, (constraint_name, local_columns, target_tables, target_columns) in expected.items():
        table = Base.metadata.tables[table_name]
        foreign_keys = _composite_foreign_keys(table)
        assert foreign_keys[constraint_name] == (
            local_columns,
            target_tables,
            target_columns,
        )


def test_new_migration_is_forward_only_and_chains_from_initial():
    migration = _migration_module()

    assert migration.revision == "ownership_vector"
    assert migration.down_revision == "initial"
    with pytest.raises(RuntimeError, match="forward-only"):
        migration.downgrade()

    source = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions" in source
    assert "SET LOCAL search_path TO public, extensions" in source
    assert "vector_cosine_ops" in source
    assert "extversion" in source
    assert "vector(1536)" in source
    assert "NOT VALID" in source
    assert "VALIDATE CONSTRAINT" in source
    assert "ENABLE ROW LEVEL SECURITY" not in source.upper()


def test_app_and_alembic_paths_include_vector_extension_schema():
    connection_source = (
        MIGRATION_PATH.parents[2] / "app" / "database" / "connection.py"
    ).read_text(encoding="utf-8")
    alembic_source = MIGRATION_PATH.parents[1] / "env.py"
    alembic_source = alembic_source.read_text(encoding="utf-8")

    assert 'POSTGRES_SEARCH_PATH = "public, extensions"' in connection_source
    assert "SET search_path TO {POSTGRES_SEARCH_PATH}" in connection_source
    assert "SET search_path TO {POSTGRES_SEARCH_PATH}" in alembic_source
