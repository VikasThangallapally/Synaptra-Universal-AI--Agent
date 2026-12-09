from scripts.diagnose_database_url import _password_encoding_is_safe
from sqlalchemy.engine import make_url


def test_percent_encoded_password_special_characters_parse_correctly():
    url = make_url(
        "postgresql://user:pa%40ss%3Aword@db.example.supabase.co:5432/postgres"
    )

    assert url.host == "db.example.supabase.co"
    assert url.port == 5432
    assert url.password == "pa@ss:word"
    assert _password_encoding_is_safe(
        "postgresql://user:pa%40ss%3Aword@db.example.supabase.co:5432/postgres"
    )


def test_unescaped_reserved_password_character_is_flagged():
    assert not _password_encoding_is_safe(
        "postgresql://user:pa@ss@db.example.supabase.co:5432/postgres"
    )
