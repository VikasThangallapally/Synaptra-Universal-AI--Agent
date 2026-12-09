import re

from scripts import preflight_database


def test_remote_initial_revision_reports_ownership_migration_pending():
    status, message = preflight_database._revision_assessment(
        ["initial"],
        True,
        "ownership_vector",
        "initial",
    )

    assert status == "PASS"
    assert "ownership_vector is pending" in message


def test_missing_remote_revision_does_not_assume_empty_database():
    status, message = preflight_database._revision_assessment(
        [],
        False,
        "ownership_vector",
        "initial",
    )

    assert status == "NOT VERIFIED"
    assert "do not infer that the database is empty" in message


def test_unexpected_remote_revision_is_a_blocker():
    status, _ = preflight_database._revision_assessment(
        ["other_revision"],
        True,
        "ownership_vector",
        "initial",
    )

    assert status == "BLOCKER"


def test_preflight_sql_statements_are_select_only():
    queries = [
        preflight_database.SERVER_INFO_QUERY,
        preflight_database.PUBLIC_OBJECTS_QUERY,
        preflight_database.EXTENSIONS_QUERY,
        preflight_database.VECTOR_AVAILABILITY_QUERY,
        preflight_database.PRIVILEGES_QUERY,
        preflight_database.INDEXES_QUERY,
        preflight_database.CONSTRAINTS_QUERY,
        preflight_database.ALEMBIC_RELATIONS_QUERY,
        preflight_database.ALEMBIC_VERSION_COLUMN_QUERY,
        preflight_database.ALEMBIC_VERSION_QUERY_PREFIX,
        preflight_database.COLUMNS_QUERY,
        preflight_database.TABLE_OWNERS_QUERY,
        preflight_database.VECTOR_COLUMN_QUERY,
        *(query for _, _, _, query, _, _ in preflight_database.OWNERSHIP_CHECKS),
    ]

    for query in queries:
        statement = str(query).lstrip()
        assert statement.upper().startswith("SELECT")
        without_literals = re.sub(r"'(?:''|[^'])*'", "''", statement)
        assert not re.search(
            r"\b(?:INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|TRUNCATE|GRANT|REVOKE)\b",
            without_literals,
            flags=re.IGNORECASE,
        )


def test_pgvector_version_gate_matches_hnsw_requirement():
    assert preflight_database._version_at_least("0.5.0", (0, 5))
    assert preflight_database._version_at_least("0.8.1", (0, 5))
    assert not preflight_database._version_at_least("0.4.0", (0, 5))
    assert not preflight_database._version_at_least(None, (0, 5))
