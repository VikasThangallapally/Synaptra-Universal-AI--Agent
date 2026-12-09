from app.core.security import hash_password, verify_password


def test_password_hashing():
    password_hash = hash_password("SecurePass123")
    assert password_hash != "SecurePass123"
    assert verify_password("SecurePass123", password_hash)
    assert not verify_password("WrongPassword123", password_hash)
