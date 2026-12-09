import os
import re
import socket
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

from app.config import get_settings


BACKEND_DIR = Path(__file__).resolve().parents[1]
SUPABASE_DIRECT_HOST = re.compile(r"db\.[a-z0-9-]+\.supabase\.co", re.IGNORECASE)
SUPABASE_POOLER_HOST = re.compile(
    r"[a-z0-9-]+\.pooler\.supabase\.com", re.IGNORECASE
)
URL_ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?DATABASE_URL\s*=", re.IGNORECASE)
UNSAFE_PASSWORD_CHARACTERS = re.compile(r"[^A-Za-z0-9._~%-]")
INVALID_PERCENT_ESCAPE = re.compile(r"%(?![0-9a-fA-F]{2})")


def _process_env_has_database_url() -> bool:
    return any(name.casefold() == "database_url" for name in os.environ)


def _assignment_count(env_file: Path) -> int:
    if not env_file.is_file():
        return 0
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return -1
    return sum(bool(URL_ASSIGNMENT.match(line)) for line in lines)


def _case_insensitive_value(values: dict[str, str | None], name: str) -> str | None:
    return next(
        (value for key, value in values.items() if key.casefold() == name.casefold()),
        None,
    )


def _password_encoding_is_safe(raw_url: str) -> bool | None:
    scheme = re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://", raw_url)
    if scheme is None:
        return None

    remainder = raw_url[scheme.end():]
    at_position = remainder.rfind("@")
    if at_position < 0:
        return None

    user_info = remainder[:at_position]
    separator = user_info.find(":")
    if separator < 0:
        return None

    raw_password = user_info[separator + 1:]
    return not (
        UNSAFE_PASSWORD_CHARACTERS.search(raw_password)
        or INVALID_PERCENT_ESCAPE.search(raw_password)
    )


def _safe_hostname(hostname: str | None) -> str:
    if hostname and re.fullmatch(r"[A-Za-z0-9.-]+", hostname):
        return hostname
    return "<missing or invalid>"


def main() -> int:
    os.chdir(BACKEND_DIR)
    env_file = BACKEND_DIR / ".env"
    settings = get_settings()
    raw_url = settings.database_url

    if _process_env_has_database_url():
        source = "process environment"
    else:
        file_values = dotenv_values(env_file, interpolate=False) if env_file.is_file() else {}
        file_url = _case_insensitive_value(file_values, "DATABASE_URL")
        source = "backend/.env" if file_url is not None else "not found"
        if source == "backend/.env":
            print(
                "Pydantic value matches literal .env value: "
                + ("yes" if file_url == raw_url else "no")
            )

    print(f"DATABASE_URL source: {source}")
    if not raw_url:
        print("URL loading: FAILED (DATABASE_URL is empty or missing).")
        return 1

    declarations = _assignment_count(env_file)
    format_issues = []
    if raw_url != raw_url.strip():
        format_issues.append("surrounding whitespace")
    if raw_url.startswith(("'", '"')) or raw_url.endswith(("'", '"')):
        format_issues.append("retained outer quotes")
    if declarations > 1:
        format_issues.append(f"{declarations} DATABASE_URL declarations")
    elif declarations < 0:
        format_issues.append("could not inspect .env declarations")
    clean_format = not format_issues
    print(
        "Whitespace/quote/declaration formatting: "
        + ("clean" if clean_format else "; ".join(format_issues))
    )

    password_encoding = _password_encoding_is_safe(raw_url)
    if password_encoding is None:
        print("Password URL encoding: could not assess URL user-info.")
    else:
        print(
            "Password URL encoding: "
            + ("safe" if password_encoding else "percent-encode reserved characters")
        )

    try:
        parsed_url = make_url(raw_url)
        from app.database.connection import engine

        effective_url = engine.url
    except Exception as exc:
        print(f"SQLAlchemy URL parsing: FAILED ({type(exc).__name__}).")
        return 1

    hostname = effective_url.host or parsed_url.host
    port = effective_url.port or parsed_url.port or 5432
    safe_hostname = _safe_hostname(hostname)
    print(f"Hostname: {safe_hostname}")
    print(f"Port: {port}")

    driver = effective_url.drivername
    driver_ok = driver == "postgresql+psycopg"
    safe_driver = (
        driver if re.fullmatch(r"[A-Za-z0-9_+.-]+", driver) else "invalid"
    )
    print(f"SQLAlchemy driver: {safe_driver}")
    print("Psycopg 3 driver check: " + ("OK" if driver_ok else "FAILED"))

    supabase_host = bool(
        hostname
        and (
            SUPABASE_DIRECT_HOST.fullmatch(hostname)
            or SUPABASE_POOLER_HOST.fullmatch(hostname)
        )
    )
    print(
        "Supabase hostname format: "
        + (
            "recognized direct/pooler format"
            if supabase_host
            else "not a recognized standard format"
        )
    )

    if not hostname:
        print("DNS resolution: skipped (hostname missing).")
        return 1
    try:
        socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        print("DNS resolution: successful.")
        dns_ok = True
    except socket.gaierror:
        print("DNS resolution: FAILED (hostname could not be resolved).")
        dns_ok = False
    except OSError as exc:
        print(f"DNS resolution: FAILED ({type(exc).__name__}).")
        dns_ok = False

    try:
        socket.getaddrinfo("example.com", 443, type=socket.SOCK_STREAM)
        resolver_ok = True
    except OSError:
        resolver_ok = False
    print(
        "General DNS resolver check: "
        + ("successful" if resolver_ok else "failed")
    )
    if not dns_ok and resolver_ok:
        print(
            "Diagnosis: DNS works generally, but the configured hostname has no "
            "resolvable record."
        )

    result_ok = (
        source != "not found"
        and clean_format
        and password_encoding is True
        and driver_ok
        and supabase_host
        and dns_ok
    )
    print("No credentials or connection string were printed.")
    return 0 if result_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
