import os
import re
import socket
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.config import get_settings


BACKEND_DIR = Path(__file__).resolve().parents[1]
URL_ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?DATABASE_URL\s*=", re.IGNORECASE)
SAFE_DISPLAY_VALUE = re.compile(r"[A-Za-z0-9._-]+")
SESSION_POOLER_USERNAME = re.compile(r"postgres\.[A-Za-z0-9]+", re.IGNORECASE)
SESSION_POOLER_HOST = re.compile(r"[A-Za-z0-9-]+\.pooler\.supabase\.com", re.IGNORECASE)
TABLES_QUERY = text(
    """
    SELECT n.nspname AS schema_name,
           format_type(a.atttypid, a.atttypmod) AS embedding_type
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    LEFT JOIN pg_attribute a
        ON a.attrelid = c.oid
        AND a.attname = 'embedding'
        AND a.attnum > 0
        AND NOT a.attisdropped
    WHERE c.relname = 'document_chunks'
      AND c.relkind IN ('r', 'p')
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
    ORDER BY n.nspname
    """
)
SCHEMA_OBJECTS_QUERY = text(
    """
    SELECT n.nspname AS schema_name, c.relname AS object_name, c.relkind
    FROM pg_namespace n
    LEFT JOIN pg_class c
        ON c.relnamespace = n.oid
        AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
    WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
      AND n.nspname NOT LIKE 'pg_toast%'
    ORDER BY n.nspname, c.relname
    """
)


def _failure_category(exc: Exception) -> str:
    original = getattr(exc, "orig", exc)
    message = str(original).lower()
    sqlstate = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    exception_name = type(original).__name__.lower()

    if sqlstate == "28P01" or any(
        phrase in message
        for phrase in (
            "password authentication failed",
            "authentication failed",
            "invalid password",
            "tenant or user not found",
            "no password supplied",
        )
    ):
        return "authentication rejected"
    if any(
        phrase in message
        for phrase in (
            "could not translate host name",
            "getaddrinfo failed",
            "name or service not known",
            "no such host",
        )
    ):
        return "DNS resolution failed"
    if any(phrase in message for phrase in ("ssl", "tls", "certificate")) or "ssl" in exception_name:
        return "SSL/TLS negotiation failed"
    if "timeout" in message or "timed out" in message or "timeout" in exception_name:
        return "connection timed out"
    if any(phrase in message for phrase in ("connection refused", "actively refused")):
        return "connection refused"
    if sqlstate:
        return f"PostgreSQL rejected the connection (SQLSTATE {sqlstate})"
    if exception_name == "operationalerror":
        return "unclassified PostgreSQL connection/handshake failure"
    return "unclassified endpoint connection failure"


def _env_metadata(env_file: Path) -> tuple[str, int, str | None]:
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return "unreadable", -1, None

    declarations = sum(bool(URL_ASSIGNMENT.match(line)) for line in lines)
    try:
        values = dotenv_values(env_file, interpolate=False)
    except (OSError, UnicodeError):
        return "unreadable", declarations, None
    configured_url = next(
        (value for key, value in values.items() if key.casefold() == "database_url"),
        None,
    )
    return "present" if configured_url else "missing", declarations, configured_url


def _safe_value(value: str | None) -> str:
    if value and SAFE_DISPLAY_VALUE.fullmatch(value):
        return value
    return "<missing or not display-safe>"


def _resolve_addresses(hostname: str, port: int) -> list[str]:
    results = socket.getaddrinfo(
        hostname,
        port,
        type=socket.SOCK_STREAM,
    )
    return sorted({result[4][0] for result in results})


def _test_tcp(addresses: list[str], port: int, timeout: float = 5.0) -> tuple[str, str | None]:
    if not addresses:
        return "not tested (DNS did not return addresses)", None

    failures: list[str] = []
    for address in addresses:
        try:
            with socket.create_connection((address, port), timeout=timeout):
                return "successful", None
        except socket.timeout:
            failures.append("timed out")
        except OSError as exc:
            if getattr(exc, "errno", None) in (10061, 111):
                failures.append("connection refused")
            else:
                failures.append("network error")

    if "timed out" in failures:
        return "failed (timed out)", "Possible firewall, ISP, VPN, or network egress restriction."
    if "connection refused" in failures:
        return "failed (connection refused)", "The endpoint is reachable, but refused TCP port 5432."
    return "failed (network error)", "Check firewall, VPN, ISP, and outbound network restrictions."


def _test_postgres_ssl(hostname: str, port: int, timeout: float = 5.0) -> str:
    request = b"\x00\x00\x00\x08\x04\xd2\x16\x2f"
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as connection:
            connection.sendall(request)
            response = connection.recv(1)
    except socket.timeout:
        return "probe timed out"
    except OSError:
        return "probe failed"
    if response == b"S":
        return "server supports TLS"
    if response == b"N":
        return "server does not support TLS"
    return "server returned an unrecognized SSL negotiation response"


def _read_vector_dimensions(connection, schema_name: str) -> set[int]:
    quote = connection.dialect.identifier_preparer.quote
    table_name = f"{quote(schema_name)}.{quote('document_chunks')}"
    rows = connection.execute(
        text(
            f"SELECT DISTINCT vector_dims(embedding) FROM {table_name} "
            "WHERE embedding IS NOT NULL"
        )
    ).scalars()
    return {int(dimensions) for dimensions in rows}


def _inspect_pgvector(connection) -> bool:
    extension_version = connection.execute(
        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
    ).scalar_one_or_none()
    if extension_version is None:
        print("pgvector extension: NOT INSTALLED")
    else:
        print(f"pgvector extension: installed (version {extension_version})")

    table_rows = connection.execute(TABLES_QUERY).all()
    if not table_rows:
        print("document_chunks table: NOT FOUND")
        print("embedding dimension: not applicable")
        return False

    print(
        "document_chunks table: found in "
        + ", ".join(_safe_value(row.schema_name) for row in table_rows)
    )
    dimensions_ok = True
    for row in table_rows:
        schema_name = row.schema_name
        embedding_type = row.embedding_type
        if embedding_type is None:
            print(
                f"{_safe_value(schema_name)}.document_chunks embedding column: NOT FOUND"
            )
            dimensions_ok = False
            continue
        if extension_version is None:
            print(
                f"{_safe_value(schema_name)}.document_chunks embedding type: "
                f"{_safe_value(embedding_type)}; dimension not checked (pgvector missing)"
            )
            dimensions_ok = False
            continue

        match = re.fullmatch(r"vector\((\d+)\)", embedding_type.lower())
        if match:
            dimensions = {int(match.group(1))}
        elif embedding_type.lower() == "vector":
            dimensions = _read_vector_dimensions(connection, schema_name)
        else:
            print(
                f"{_safe_value(schema_name)}.document_chunks embedding type: "
                f"{_safe_value(embedding_type)} (not pgvector)"
            )
            dimensions_ok = False
            continue

        if not dimensions:
            print(
                f"{_safe_value(schema_name)}.document_chunks embedding dimension: "
                "unknown (unbounded vector column has no populated rows)"
            )
            dimensions_ok = False
        else:
            display_dimensions = ", ".join(str(value) for value in sorted(dimensions))
            print(
                f"{_safe_value(schema_name)}.document_chunks embedding dimension(s): "
                f"{display_dimensions}"
            )
            if dimensions != {1536}:
                dimensions_ok = False

    return dimensions_ok


def _inspect_schema_objects(connection) -> None:
    rows = connection.execute(SCHEMA_OBJECTS_QUERY).all()
    if not rows:
        print("Non-system schemas and relations: none found")
        return

    schemas: dict[str, list[str]] = {}
    for row in rows:
        schema_name = row.schema_name
        schemas.setdefault(schema_name, [])
        if row.object_name is not None:
            schemas[schema_name].append(row.object_name)

    print("Non-system schemas and relations:")
    for schema_name, objects in schemas.items():
        safe_schema = _safe_value(schema_name)
        safe_objects = [_safe_value(name) for name in objects]
        print(
            f"  {safe_schema}: "
            + (", ".join(safe_objects) if safe_objects else "(no tables/views)")
        )


def main() -> int:
    os.chdir(BACKEND_DIR)
    env_file = BACKEND_DIR / ".env"
    env_status, declaration_count, file_url = _env_metadata(env_file)
    settings = get_settings()
    raw_url = settings.database_url

    process_url = next(
        (value for key, value in os.environ.items() if key.casefold() == "database_url"),
        None,
    )
    if process_url:
        source = "process environment"
    elif file_url:
        source = "backend/.env"
    else:
        source = "not configured"

    print("=== Environment ===")
    print(f"DATABASE_URL source: {source}")
    print(f"backend/.env status: {env_status}")
    print(f"DATABASE_URL declarations in backend/.env: {declaration_count}")
    print(
        "Pydantic value matches selected source: "
        + (
            "yes"
            if raw_url and raw_url == (process_url if process_url else file_url)
            else "no"
        )
    )
    if not raw_url:
        print("Environment configuration: FAILED (DATABASE_URL is empty).")
        return 1

    try:
        parsed_url = make_url(raw_url)
        from app.database.connection import engine

        effective_url = engine.url
    except Exception as exc:
        print(f"SQLAlchemy URL parsing: FAILED ({type(exc).__name__}).")
        print("Credentials and raw driver details are withheld.")
        return 1

    hostname = effective_url.host or parsed_url.host
    port = effective_url.port or parsed_url.port or 5432
    database_name = _safe_value(effective_url.database)
    username = effective_url.username
    pooler_username_matches = bool(
        username and SESSION_POOLER_USERNAME.fullmatch(username)
    )
    safe_hostname = _safe_value(hostname)
    print(f"Hostname: {safe_hostname}")
    print(f"Port: {port}")
    print(f"Database: {database_name}")
    print(f"Configured username: {_safe_value(username)}")
    print(
        "Session Pooler hostname format: "
        + ("recognized" if hostname and SESSION_POOLER_HOST.fullmatch(hostname) else "not recognized")
    )
    print(
        "Configured username matches postgres.<project-ref> format: "
        + ("yes" if pooler_username_matches else "no")
    )
    print(f"SQLAlchemy driver: {effective_url.drivername}")
    print(
        "Psycopg 3 driver check: "
        + ("OK" if effective_url.drivername == "postgresql+psycopg" else "FAILED")
    )
    sslmode = effective_url.query.get("sslmode")
    if isinstance(sslmode, str) and re.fullmatch(r"[A-Za-z0-9_-]+", sslmode):
        print(f"Configured SSL mode: {sslmode}")
    else:
        print("Configured SSL mode: not explicitly set")

    if not hostname:
        print("DNS status: FAILED (hostname is missing).")
        addresses: list[str] = []
    else:
        try:
            addresses = _resolve_addresses(hostname, port)
            print("DNS status: SUCCESS")
            print("Resolved IP addresses: " + ", ".join(addresses))
        except socket.gaierror:
            addresses = []
            print("DNS status: FAILED (configured hostname could not be resolved).")
            print("Resolved IP addresses: none")
        except OSError as exc:
            addresses = []
            print(f"DNS status: FAILED ({type(exc).__name__}).")
            print("Resolved IP addresses: none")

    tcp_status, tcp_guidance = _test_tcp(addresses, port)
    print(f"TCP {port} status: {tcp_status}")
    if tcp_guidance:
        print(f"Network guidance: {tcp_guidance}")
    if hostname and addresses:
        print(f"PostgreSQL SSL capability: {_test_postgres_ssl(hostname, port)}")

    print("=== PostgreSQL ===")
    try:
        with engine.connect() as connection:
            version, current_database, current_user = connection.execute(
                text("SELECT version(), current_database(), current_user")
            ).one()
            print("PostgreSQL connection/authentication: SUCCESS")
            print(f"Server version: {version}")
            print(f"Connected database: {_safe_value(current_database)}")
            print(f"Authenticated database role: {_safe_value(current_user)}")
            print(
                "Connected database matches configured name: "
                + ("yes" if current_database == effective_url.database else "no")
            )
            driver_connection = connection.connection.driver_connection
            ssl_in_use = getattr(driver_connection.info, "ssl_in_use", None)
            print(
                "Client-to-pooler SSL status: "
                + (
                    "ACTIVE (sslmode=require; connection succeeded)"
                    if effective_url.query.get("sslmode") == "require"
                    else "ACTIVE"
                    if ssl_in_use is True
                    else "NOT ACTIVE"
                    if ssl_in_use is False
                    else "connected; driver could not report TLS state"
                )
            )

            print("=== Existing schemas and tables ===")
            _inspect_schema_objects(connection)
            print("=== pgvector ===")
            try:
                vector_ok = _inspect_pgvector(connection)
            except Exception as exc:
                vector_ok = False
                print(
                    f"pgvector/schema inspection: FAILED ({type(exc).__name__}); "
                    "raw database details withheld"
                )
            print("Read-only diagnostic complete; no records or schema were modified.")
            return 0 if vector_ok else 1
    except Exception as exc:
        category = _failure_category(exc)
        print(f"PostgreSQL connection: FAILED ({category})")
        print("PostgreSQL authentication: NOT VERIFIED (no session established)")
        print(f"Sanitized driver exception class: {type(exc).__name__}")
        if category == "SSL/TLS negotiation failed":
            print("SSL status: FAILED")
        elif category in ("DNS resolution failed", "connection timed out", "connection refused"):
            print("SSL status: NOT REACHED")
        else:
            print("SSL status: NOT DETERMINED")
        print("pgvector status: NOT CHECKED (PostgreSQL connection was not established)")
        print(f"Exact failure category: {category}")
        print("Raw driver error and credentials are withheld.")
        if category == "authentication rejected":
            print(
                "Correction: verify the current Supabase Session Pooler username "
                "and password; keep reserved password characters URL-encoded."
            )
        elif not pooler_username_matches:
            print(
                "Correction: compare the configured username with the exact "
                "Session Pooler username shown by Supabase Connect. It does not "
                "match the common postgres.<project-ref> format; no value was changed."
            )
        elif category == "SSL/TLS negotiation failed":
            print(
                "Correction: use the SSL requirements and certificate settings "
                "shown in the Supabase connection details."
            )
        elif category == "DNS resolution failed":
            print(
                "Correction: confirm the Session Pooler host in Supabase settings "
                "and check the active DNS/VPN/network."
            )
        elif category in ("connection timed out", "connection refused"):
            print(
                "Correction: check network egress/firewall rules and confirm "
                "Session Pooler port 5432 is reachable."
            )
        else:
            print(
                "Correction: verify endpoint availability and Supabase connection "
                "settings; no secrets were displayed."
            )
        return 1


if __name__ == "__main__":
    sys.exit(main())
