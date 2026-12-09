"""Read-only deployment preflight for the ownership_vector migration."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, URL, make_url


BACKEND_DIR = Path(__file__).resolve().parents[1]
EXPECTED_HEAD = "ownership_vector"
EXPECTED_PARENT = "initial"
APP_TABLES = (
    "users",
    "conversations",
    "documents",
    "messages",
    "document_chunks",
    "agent_tasks",
    "tool_executions",
    "usage_logs",
)
MIGRATED_TABLES = (
    "conversations",
    "documents",
    "messages",
    "document_chunks",
    "agent_tasks",
    "tool_executions",
)
VECTOR_COLUMN_QUERY = text(
    """
    SELECT format_type(a.atttypid, a.atttypmod) AS embedding_type
    FROM pg_attribute a
    JOIN pg_class c ON c.oid = a.attrelid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relname = 'document_chunks'
      AND c.relkind IN ('r', 'p')
      AND a.attname = 'embedding'
      AND a.attnum > 0
      AND NOT a.attisdropped
    """
)
SAFE_DISPLAY = re.compile(r"[A-Za-z0-9_.:+-]{1,160}")
RELATION_KINDS = {
    "r": "table",
    "p": "partitioned table",
    "v": "view",
    "m": "materialized view",
    "f": "foreign table",
}

SERVER_INFO_QUERY = text(
    """
    SELECT current_setting('server_version') AS server_version,
           current_setting('server_version_num')::integer AS server_version_num,
           current_database() AS database_name,
           current_user AS role_name,
           COALESCE(
               (SELECT rolsuper FROM pg_roles WHERE rolname = current_user),
               false
           ) AS is_superuser
    """
)
PUBLIC_OBJECTS_QUERY = text(
    """
    SELECT c.relname AS object_name, c.relkind
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
    ORDER BY c.relname
    """
)
EXTENSIONS_QUERY = text(
    """
    SELECT e.extname, e.extversion, n.nspname AS schema_name
    FROM pg_extension e
    JOIN pg_namespace n ON n.oid = e.extnamespace
    ORDER BY e.extname
    """
)
VECTOR_AVAILABILITY_QUERY = text(
    """
    SELECT default_version, installed_version
    FROM pg_available_extensions
    WHERE name = 'vector'
    """
)
PRIVILEGES_QUERY = text(
    """
    SELECT has_database_privilege(
               current_user, current_database(), 'CREATE'
           ) AS database_create,
           has_schema_privilege(current_user, 'public', 'USAGE')
               AS public_usage,
           has_schema_privilege(current_user, 'public', 'CREATE')
               AS public_create,
           EXISTS (
               SELECT 1 FROM pg_namespace WHERE nspname = 'extensions'
           ) AS extensions_schema_exists,
           COALESCE((
               SELECT has_schema_privilege(current_user, oid, 'USAGE')
               FROM pg_namespace WHERE nspname = 'extensions'
           ), false) AS extensions_usage,
           COALESCE((
               SELECT has_schema_privilege(current_user, oid, 'CREATE')
               FROM pg_namespace WHERE nspname = 'extensions'
           ), false) AS extensions_create,
           (
               SELECT n.nspname
               FROM pg_extension e
               JOIN pg_namespace n ON n.oid = e.extnamespace
               WHERE e.extname = 'vector'
           ) AS vector_schema
    """
)
INDEXES_QUERY = text(
    """
    SELECT table_class.relname AS table_name,
           index_class.relname AS index_name,
           access_method.amname AS access_method,
           index_info.indisunique AS is_unique,
           index_info.indisvalid AS is_valid,
           string_agg(
               COALESCE(attribute.attname::text, '<expression>'),
               ', ' ORDER BY index_column.ordinality
           ) AS columns
    FROM pg_index index_info
    JOIN pg_class table_class ON table_class.oid = index_info.indrelid
    JOIN pg_namespace table_schema ON table_schema.oid = table_class.relnamespace
    JOIN pg_class index_class ON index_class.oid = index_info.indexrelid
    JOIN pg_am access_method ON access_method.oid = index_class.relam
    CROSS JOIN LATERAL
        unnest(index_info.indkey) WITH ORDINALITY
        AS index_column(attnum, ordinality)
    LEFT JOIN pg_attribute attribute
      ON attribute.attrelid = table_class.oid
     AND attribute.attnum = index_column.attnum
    WHERE table_schema.nspname = 'public'
    GROUP BY table_class.relname, index_class.relname, access_method.amname,
             index_info.indisunique, index_info.indisvalid
    ORDER BY table_class.relname, index_class.relname
    """
)
CONSTRAINTS_QUERY = text(
    """
    SELECT table_class.relname AS table_name,
           constraint_info.conname AS constraint_name,
           constraint_info.contype AS constraint_type,
           ARRAY(
               SELECT attribute.attname::text
               FROM unnest(constraint_info.conkey)
                    WITH ORDINALITY AS key_column(attnum, ordinality)
               JOIN pg_attribute attribute
                 ON attribute.attrelid = table_class.oid
                AND attribute.attnum = key_column.attnum
               ORDER BY key_column.ordinality
           ) AS columns,
           referenced_class.relname AS referenced_table,
           ARRAY(
               SELECT attribute.attname::text
               FROM unnest(constraint_info.confkey)
                    WITH ORDINALITY AS key_column(attnum, ordinality)
               JOIN pg_attribute attribute
                 ON attribute.attrelid = referenced_class.oid
                AND attribute.attnum = key_column.attnum
               ORDER BY key_column.ordinality
           ) AS referenced_columns,
           CASE constraint_info.confdeltype
               WHEN 'a' THEN 'NO ACTION'
               WHEN 'r' THEN 'RESTRICT'
               WHEN 'c' THEN 'CASCADE'
               WHEN 'n' THEN 'SET NULL'
               WHEN 'd' THEN 'SET DEFAULT'
               ELSE NULL
           END AS on_delete,
           constraint_info.convalidated AS is_validated,
           constraint_info.condeferrable AS is_deferrable
    FROM pg_constraint constraint_info
    JOIN pg_class table_class ON table_class.oid = constraint_info.conrelid
    JOIN pg_namespace table_schema ON table_schema.oid = table_class.relnamespace
    LEFT JOIN pg_class referenced_class
      ON referenced_class.oid = constraint_info.confrelid
    WHERE table_schema.nspname = 'public'
    ORDER BY table_class.relname, constraint_info.conname
    """
)
ALEMBIC_RELATIONS_QUERY = text(
    """
    SELECT n.nspname AS schema_name, c.relkind
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relname = 'alembic_version'
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
    ORDER BY n.nspname
    """
)
ALEMBIC_VERSION_COLUMN_QUERY = text(
    """
    SELECT EXISTS (
        SELECT 1
        FROM pg_attribute a
        WHERE a.attrelid = to_regclass(:qualified_table)
          AND a.attname = 'version_num'
          AND a.attnum > 0
          AND NOT a.attisdropped
    )
    """
)
ALEMBIC_VERSION_QUERY_PREFIX = "SELECT version_num FROM "
COLUMNS_QUERY = text(
    """
    SELECT c.relname AS table_name, a.attname AS column_name
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_attribute a ON a.attrelid = c.oid
    WHERE n.nspname = 'public'
      AND c.relkind IN ('r', 'p')
      AND c.relname::text = ANY(:table_names)
      AND a.attnum > 0
      AND NOT a.attisdropped
    """
)
TABLE_OWNERS_QUERY = text(
    """
    SELECT c.relname AS table_name,
           pg_get_userbyid(c.relowner) AS owner_name,
           (c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user))
               AS owned_by_current_role
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public'
      AND c.relname::text = ANY(:table_names)
      AND c.relkind IN ('r', 'p')
    ORDER BY c.relname
    """
)
OWNERSHIP_CHECKS = (
    (
        "messages/conversations",
        "messages",
        "conversations",
        """
        SELECT count(*)
        FROM public.messages child
        LEFT JOIN public.conversations parent
          ON parent.id = child.conversation_id
        WHERE parent.id IS NULL
           OR child.user_id IS DISTINCT FROM parent.user_id
        """,
        {"conversation_id", "user_id"},
        {"id", "user_id"},
    ),
    (
        "document_chunks/documents",
        "document_chunks",
        "documents",
        """
        SELECT count(*)
        FROM public.document_chunks child
        LEFT JOIN public.documents parent
          ON parent.id = child.document_id
        WHERE parent.id IS NULL
           OR child.user_id IS DISTINCT FROM parent.user_id
        """,
        {"document_id", "user_id"},
        {"id", "user_id"},
    ),
    (
        "agent_tasks/conversations",
        "agent_tasks",
        "conversations",
        """
        SELECT count(*)
        FROM public.agent_tasks child
        LEFT JOIN public.conversations parent
          ON parent.id = child.conversation_id
        WHERE child.conversation_id IS NOT NULL
          AND (
              parent.id IS NULL
              OR child.user_id IS DISTINCT FROM parent.user_id
          )
        """,
        {"conversation_id", "user_id"},
        {"id", "user_id"},
    ),
    (
        "tool_executions/agent_tasks",
        "tool_executions",
        "agent_tasks",
        """
        SELECT count(*)
        FROM public.tool_executions child
        LEFT JOIN public.agent_tasks parent
          ON parent.id = child.task_id
        WHERE child.task_id IS NOT NULL
          AND (
              parent.id IS NULL
              OR child.user_id IS DISTINCT FROM parent.user_id
          )
        """,
        {"task_id", "user_id"},
        {"id", "user_id"},
    ),
)


def _display(value: object | None) -> str:
    if value is None:
        return "<none>"
    candidate = str(value)
    if SAFE_DISPLAY.fullmatch(candidate):
        return candidate
    return "<omitted: nonstandard value>"


def _revision_assessment(
    remote_revisions: list[str],
    version_table_found: bool,
    local_head: str,
    local_parent: str | None,
    remote_issue: str | None = None,
) -> tuple[str, str]:
    if remote_issue:
        return "BLOCKER", remote_issue
    if len(remote_revisions) > 1:
        return "BLOCKER", "Remote Alembic state contains multiple revision rows."
    if not version_table_found or not remote_revisions:
        return (
            "NOT VERIFIED",
            "No single remote Alembic revision was found; do not infer that the database is empty.",
        )

    remote = remote_revisions[0]
    if remote == EXPECTED_PARENT and local_head == EXPECTED_HEAD and local_parent == EXPECTED_PARENT:
        return "PASS", f"Remote is at {EXPECTED_PARENT}; {EXPECTED_HEAD} is pending."
    if remote == local_head and local_head == EXPECTED_HEAD:
        return "PASS", f"Remote is already at local head {EXPECTED_HEAD}."
    return (
        "BLOCKER",
        f"Remote revision {_display(remote)} does not match the expected local deployment path.",
    )


def _load_local_graph() -> tuple[list[str], str | None]:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    heads = script.get_heads()
    revision = script.get_revision(EXPECTED_HEAD)
    parent = revision.down_revision if revision is not None else None
    if isinstance(parent, tuple):
        parent = ",".join(parent)
    return heads, parent


def _get_engine():
    from app.config import get_settings

    settings = get_settings()
    url: URL = make_url(settings.database_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use the Psycopg 3 PostgreSQL driver")
    return create_engine(url, hide_parameters=True)


def _read_remote_revisions(
    connection: Connection,
) -> tuple[bool, list[str], str | None]:
    relations = connection.execute(ALEMBIC_RELATIONS_QUERY).all()
    if not relations:
        return False, [], None
    if len(relations) != 1:
        return True, [], "Multiple alembic_version relations were found."
    if relations[0].relkind not in {"r", "p"}:
        return True, [], "The alembic_version object is not a table."

    schema_name = relations[0].schema_name
    preparer = connection.dialect.identifier_preparer
    qualified_table = (
        f"{preparer.quote_schema(schema_name)}."
        f"{preparer.quote('alembic_version')}"
    )
    has_version_column = connection.execute(
        ALEMBIC_VERSION_COLUMN_QUERY,
        {"qualified_table": qualified_table},
    ).scalar_one()
    if not has_version_column:
        return True, [], "The alembic_version table has no version_num column."

    revisions = connection.execute(
        text(f"{ALEMBIC_VERSION_QUERY_PREFIX}{qualified_table}")
    ).scalars().all()
    return True, [str(revision) for revision in revisions], None


def _version_at_least(version: str | None, minimum: tuple[int, int]) -> bool:
    if version is None:
        return False
    match = re.match(r"^(\d+)\.(\d+)", version)
    return bool(match and tuple(map(int, match.groups())) >= minimum)


def _inspect_objects(
    connection: Connection,
    reporter,
    remote_revisions: list[str],
    version_table_found: bool,
) -> None:
    objects = connection.execute(PUBLIC_OBJECTS_QUERY).all()
    public_tables = {
        row.object_name for row in objects if row.relkind in {"r", "p"}
    }
    if not objects:
        reporter.report(
            "WARNING",
            "public has no visible tables or views; this alone does not prove the database is empty.",
        )
    else:
        reporter.report("PASS", f"Found {len(objects)} public tables/views/relations.")
        for row in objects:
            reporter.detail(
                f"public.{_display(row.object_name)} "
                f"({_display(RELATION_KINDS.get(row.relkind))})"
            )
    if len(remote_revisions) == 1 and remote_revisions[0] in {
        EXPECTED_PARENT,
        EXPECTED_HEAD,
    }:
        missing_tables = set(APP_TABLES) - public_tables
        if missing_tables:
            reporter.report(
                "BLOCKER",
                "The recorded Alembic revision requires public application tables "
                "that are missing: "
                + ", ".join(sorted(_display(name) for name in missing_tables))
                + ".",
            )
    elif not remote_revisions and public_tables & set(APP_TABLES):
        reporter.report(
            "NOT VERIFIED",
            "Public application tables exist without a single remote Alembic revision; "
            "treat this as a potentially initialized or partial schema.",
        )
    elif not version_table_found and not public_tables:
        reporter.report(
            "NOT VERIFIED",
            "No Alembic revision table or public application tables were found; "
            "other schemas and database objects were not inferred to be empty.",
        )

    extensions = connection.execute(EXTENSIONS_QUERY).all()
    if extensions:
        reporter.report("PASS", f"Found {len(extensions)} installed extension(s).")
        for extension in extensions:
            reporter.detail(
                f"{_display(extension.extname)} "
                f"version={_display(extension.extversion)} "
                f"schema={_display(extension.schema_name)}"
            )
    else:
        reporter.report("WARNING", "No installed PostgreSQL extensions were found.")

    availability = connection.execute(VECTOR_AVAILABILITY_QUERY).one_or_none()
    installed = next(
        (extension for extension in extensions if extension.extname == "vector"),
        None,
    )
    if installed is not None:
        reporter.report(
            "PASS",
            f"pgvector is installed: version={_display(installed.extversion)}, "
            f"schema={_display(installed.schema_name)}.",
        )
        if installed.schema_name not in {"public", "extensions"}:
            reporter.report(
                "BLOCKER",
                "pgvector is outside the schemas supported by the migration search path.",
            )
        if not _version_at_least(installed.extversion, (0, 5)):
            reporter.report(
                "BLOCKER",
                "Installed pgvector is older than the migration's HNSW minimum (0.5.0).",
            )
        if availability is None:
            reporter.report(
                "WARNING",
                "pgvector is installed, but no available-extension metadata row was found.",
            )
    elif availability is None:
        reporter.report(
            "BLOCKER",
            "pgvector is not installed and is not listed as available to this server.",
        )
    else:
        if _version_at_least(availability.default_version, (0, 5)):
            reporter.report(
                "WARNING",
                "pgvector is not installed; an acceptable default version is available, "
                "but no extension was created by this diagnostic.",
            )
        else:
            reporter.report(
                "BLOCKER",
                "The available default pgvector version is missing or older than 0.5.0.",
            )
        reporter.detail(
            f"Available default version={_display(availability.default_version)}"
        )

def _inspect_privileges(connection: Connection, reporter, is_superuser: bool) -> None:
    privileges = connection.execute(PRIVILEGES_QUERY).one()
    reporter.report(
        "PASS" if privileges.database_create else "WARNING",
        f"Current role database CREATE privilege: {privileges.database_create}.",
    )
    reporter.detail(
        f"public schema: exists=yes, USAGE={privileges.public_usage}, "
        f"CREATE={privileges.public_create}"
    )
    reporter.detail(
        f"extensions schema: exists={privileges.extensions_schema_exists}, "
        f"USAGE={privileges.extensions_usage}, "
        f"CREATE={privileges.extensions_create}"
    )
    reporter.detail(f"Current role superuser: {is_superuser}.")
    if not privileges.public_usage:
        reporter.report("BLOCKER", "The current role lacks USAGE on public.")
    else:
        reporter.report("PASS", "The current role has USAGE on public.")

    if not privileges.extensions_schema_exists:
        if not privileges.database_create and not is_superuser:
            reporter.report(
                "BLOCKER",
                "The extensions schema is absent and the current role lacks database CREATE.",
            )
        else:
            reporter.report(
                "WARNING",
                "The extensions schema is absent; schema creation is permitted by catalog grants, "
                "but was not attempted.",
            )
    elif privileges.vector_schema == "extensions" and not privileges.extensions_usage:
        reporter.report("BLOCKER", "The current role lacks USAGE on extensions.")
    elif (
        privileges.vector_schema is None
        and not privileges.extensions_create
        and not is_superuser
    ):
        reporter.report(
            "BLOCKER",
            "pgvector is not installed and the current role lacks CREATE on extensions.",
        )
    else:
        reporter.report(
            "PASS",
            "The extensions schema privileges match the observed extension state.",
        )

    if (
        privileges.vector_schema is None
        and not privileges.public_create
        and not is_superuser
    ):
        reporter.report(
            "WARNING",
            "If the remote has no Alembic revision, the initial migration may need "
            "CREATE on public to install pgvector; verify the migration role.",
        )
    reporter.report(
        "WARNING",
        "Catalog privilege metadata cannot guarantee Supabase will authorize CREATE EXTENSION; "
        "confirm the migration role and provider policy before deployment.",
    )

    owners = connection.execute(
        TABLE_OWNERS_QUERY,
        {"table_names": list(MIGRATED_TABLES)},
    ).all()
    if not owners:
        reporter.report(
            "NOT VERIFIED",
            "No application table owners exist to inspect; if the initial migration runs, "
            "its executing role should own the tables it creates.",
        )
        return

    not_owned = [row for row in owners if not row.owned_by_current_role]
    for row in owners:
        reporter.detail(
            f"public.{_display(row.table_name)} owner={_display(row.owner_name)} "
            f"owned_by_current_role={row.owned_by_current_role}"
        )
    if not_owned and not is_superuser:
        reporter.report(
            "BLOCKER",
            "The connected role does not own every existing application table required by the migration.",
        )
    else:
        reporter.report(
            "PASS",
            "The connected role owns the inspected application tables or is a superuser.",
        )


def _inspect_constraints_and_indexes(connection: Connection, reporter) -> None:
    indexes = connection.execute(INDEXES_QUERY).all()
    reporter.report("PASS", f"Found {len(indexes)} public index(es).")
    for index in indexes:
        reporter.detail(
            f"{_display(index.table_name)}.{_display(index.index_name)} "
            f"({ _display(index.access_method) }; columns={_display(index.columns)}; "
            f"unique={index.is_unique}; valid={index.is_valid})"
        )

    constraints = connection.execute(CONSTRAINTS_QUERY).all()
    reporter.report("PASS", f"Found {len(constraints)} public constraint(s).")
    for constraint in constraints:
        local_columns = ", ".join(_display(column) for column in (constraint.columns or []))
        referenced_columns = ", ".join(
            _display(column) for column in (constraint.referenced_columns or [])
        )
        referenced = (
            f" -> {_display(constraint.referenced_table)}({referenced_columns})"
            if constraint.referenced_table
            else ""
        )
        reporter.detail(
            f"{_display(constraint.table_name)}.{_display(constraint.constraint_name)} "
            f"type={_display(constraint.constraint_type)} columns=({local_columns})"
            f"{referenced} validated={constraint.is_validated} "
            f"deferrable={constraint.is_deferrable}"
        )


def _inspect_ownership_data(connection: Connection, reporter) -> None:
    rows = connection.execute(COLUMNS_QUERY, {"table_names": list(APP_TABLES)}).all()
    columns: dict[str, set[str]] = {}
    for row in rows:
        columns.setdefault(row.table_name, set()).add(row.column_name)

    for label, child, parent, query, child_columns, parent_columns in OWNERSHIP_CHECKS:
        missing = (
            child_columns - columns.get(child, set())
        ) | (
            parent_columns - columns.get(parent, set())
        )
        if missing:
            reporter.report(
                "NOT VERIFIED",
                f"Ownership check {label} was skipped; required tables/columns are missing.",
            )
            continue

        violation_count = connection.execute(text(query)).scalar_one()
        if violation_count:
            reporter.report(
                "BLOCKER",
                f"Ownership check {label} found {violation_count} orphaned or cross-owner row(s).",
            )
        else:
            reporter.report("PASS", f"Ownership check {label}: no violations found.")

    embedding = connection.execute(VECTOR_COLUMN_QUERY).scalar_one_or_none()
    if embedding is None:
        reporter.report(
            "NOT VERIFIED",
            "public.document_chunks.embedding is not present; vector type was not checked.",
        )
    elif embedding != "vector(1536)":
        reporter.report(
            "BLOCKER",
            "public.document_chunks.embedding is "
            f"{_display(embedding)}, not vector(1536).",
        )
    else:
        reporter.report(
            "PASS",
            "public.document_chunks.embedding is vector(1536).",
        )


class Reporter:
    def __init__(self) -> None:
        self.blockers = 0
        self.warnings = 0
        self.not_verified = 0

    def report(self, status: str, message: str) -> None:
        print(f"{status}: {message}")
        if status == "BLOCKER":
            self.blockers += 1
        elif status == "WARNING":
            self.warnings += 1
        elif status == "NOT VERIFIED":
            self.not_verified += 1

    @staticmethod
    def detail(message: str) -> None:
        print(f"  - {message}")

    def exit_code(self) -> int:
        if self.blockers:
            return 2
        if self.warnings or self.not_verified:
            return 1
        return 0


def main() -> int:
    os.chdir(BACKEND_DIR)
    reporter = Reporter()

    try:
        local_heads, local_parent = _load_local_graph()
    except Exception as exc:
        reporter.report(
            "BLOCKER",
            f"Could not inspect local Alembic graph ({type(exc).__name__}); details withheld.",
        )
        return reporter.exit_code()

    if local_heads != [EXPECTED_HEAD] or local_parent != EXPECTED_PARENT:
        reporter.report(
            "BLOCKER",
            "Local Alembic graph differs from the expected single head "
            f"{EXPECTED_HEAD} parented by {EXPECTED_PARENT}.",
        )
        reporter.detail(
            "Local heads: " + (", ".join(map(_display, local_heads)) or "<none>")
        )
    else:
        reporter.report(
            "PASS",
            f"Local graph has one head: {EXPECTED_HEAD} (parent: {EXPECTED_PARENT}).",
        )

    try:
        engine = _get_engine()
    except Exception as exc:
        reporter.report(
            "BLOCKER",
            f"Could not initialize the configured Psycopg engine ({type(exc).__name__}); "
            "connection details withheld.",
        )
        return reporter.exit_code()

    try:
        with engine.connect() as connection:
            info = connection.execute(SERVER_INFO_QUERY).one()
            reporter.report(
                "PASS",
                f"Connected to PostgreSQL {_display(info.server_version)}; "
                f"database={_display(info.database_name)}; "
                f"role={_display(info.role_name)}.",
            )

            if info.server_version_num < 110000:
                reporter.report(
                    "BLOCKER",
                    "PostgreSQL is older than the migration's HNSW minimum (11).",
                )
            else:
                reporter.report("PASS", "PostgreSQL version meets the HNSW minimum.")

            version_table_found, remote_revisions, remote_issue = (
                _read_remote_revisions(connection)
            )
            status, message = _revision_assessment(
                remote_revisions,
                version_table_found,
                local_heads[0] if len(local_heads) == 1 else "",
                local_parent,
                remote_issue,
            )
            reporter.report(status, message)
            if remote_revisions:
                reporter.detail(
                    "Remote revision(s): "
                    + ", ".join(_display(revision) for revision in remote_revisions)
                )

            _inspect_objects(
                connection,
                reporter,
                remote_revisions,
                version_table_found,
            )
            _inspect_privileges(connection, reporter, info.is_superuser)
            _inspect_constraints_and_indexes(connection, reporter)
            _inspect_ownership_data(connection, reporter)
    except Exception as exc:
        reporter.report(
            "BLOCKER",
            f"Read-only database inspection failed ({type(exc).__name__}); "
            "raw database errors and connection details were withheld.",
        )
    finally:
        engine.dispose()

    print(
        "Summary: "
        f"{reporter.blockers} blocker(s), "
        f"{reporter.warnings} warning(s), "
        f"{reporter.not_verified} check(s) not verified."
    )
    print("No DDL, migrations, extension changes, or record modifications were issued.")
    return reporter.exit_code()


if __name__ == "__main__":
    sys.exit(main())
