# backend/tests/unit/test_auth.py
from app.auth.security import hash_password, verify_password, create_access_token, decode_token


def test_password_hash_roundtrip():
    hashed = hash_password("secret123")
    assert verify_password("secret123", hashed)
    assert not verify_password("wrong", hashed)


def test_token_roundtrip():
    token = create_access_token(subject="user-1", role="controller")
    payload = decode_token(token)
    assert payload["sub"] == "user-1"
    assert payload["scope"] == "controller"