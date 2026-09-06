from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import deps


def _credentials(token):
    return SimpleNamespace(credentials=token)


def test_get_current_user_requires_bearer_credentials():
    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(None)

    assert exc.value.status_code == 401


def test_get_current_user_decodes_token(monkeypatch):
    monkeypatch.setattr(
        deps.auth_service,
        "decode_token",
        lambda token: {"sub": "alice", "role": "doctor"},
    )

    assert deps.get_current_user(_credentials("valid-token")) == {
        "username": "alice",
        "role": "doctor",
    }


def test_get_current_user_maps_decode_error_to_401(monkeypatch):
    def reject(_token):
        raise ValueError("bad token")

    monkeypatch.setattr(deps.auth_service, "decode_token", reject)

    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(_credentials("invalid-token"))

    assert exc.value.status_code == 401


def test_require_admin_accepts_admin_and_rejects_other_roles():
    admin = {"username": "root", "role": "admin"}
    assert deps.require_admin(admin) is admin

    with pytest.raises(HTTPException) as exc:
        deps.require_admin({"username": "doctor-a", "role": "doctor"})

    assert exc.value.status_code == 403
