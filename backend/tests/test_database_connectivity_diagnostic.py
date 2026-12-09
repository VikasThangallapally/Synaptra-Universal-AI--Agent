from scripts.check_database_connectivity import _failure_category


def test_connection_failure_reason_does_not_expose_driver_details():
    driver_message = (
        "could not translate host name 'db.example.supabase.co' to address; "
        "password=secret-value"
    )

    reason = _failure_category(RuntimeError(driver_message))

    assert reason == "DNS resolution failed"
    assert "secret-value" not in reason
    assert "db.example.supabase.co" not in reason


def test_connection_failure_categories_cover_auth_ssl_and_timeout():
    assert _failure_category(
        RuntimeError("Tenant or user not found")
    ) == "authentication rejected"
    assert _failure_category(
        RuntimeError("SSL certificate verification failed")
    ) == "SSL/TLS negotiation failed"
    assert _failure_category(
        TimeoutError("connection timed out")
    ) == "connection timed out"
