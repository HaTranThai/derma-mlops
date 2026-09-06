from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import settings
from app.services import auth_service


def test_password_hash_round_trip_and_wrong_password():
    password_hash = auth_service.hash_password("correct-horse")

    assert password_hash != "correct-horse"
    assert auth_service.verify_password("correct-horse", password_hash) is True
    assert auth_service.verify_password("wrong-battery", password_hash) is False


def test_verify_password_rejects_malformed_hash():
    assert auth_service.verify_password("secret", "not-a-bcrypt-hash") is False


def test_access_token_contains_identity_and_role(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", "unit-test-secret")
    monkeypatch.setattr(settings, "JWT_EXPIRE_MINUTES", 15)

    token = auth_service.create_access_token("doctor-a", "doctor")
    payload = auth_service.decode_token(token)

    assert payload["sub"] == "doctor-a"
    assert payload["role"] == "doctor"
    assert datetime.fromtimestamp(payload["exp"], timezone.utc) > datetime.now(timezone.utc)


def test_decode_token_rejects_expired_token(monkeypatch):
    monkeypatch.setattr(settings, "JWT_SECRET", "unit-test-secret")
    token = jwt.encode(
        {
            "sub": "doctor-a",
            "role": "doctor",
            "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
        },
        settings.JWT_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        auth_service.decode_token(token)
