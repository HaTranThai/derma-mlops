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


def test_get_current_user_rechecks_signed_identity_and_uses_database_role(monkeypatch):
    monkeypatch.setattr(deps.auth_service, "decode_token", lambda _: {
        "sub": "alice", "role": "admin", "uid": 7, "rev": 2,
    })
    monkeypatch.setattr(deps.user_repository, "get_session_user", lambda uid: {
        "username": "alice", "role": "doctor", "id": uid, "auth_version": 2,
    })
    assert deps.get_current_user(_credentials("valid-token")) == {
        "username": "alice", "role": "doctor", "id": 7,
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


@pytest.mark.parametrize("account", [None, {"id": 17, "username": "nurse-a", "role": "nurse", "auth_version": 5}])
def test_deleted_account_and_reset_password_invalidate_old_token(monkeypatch, account):
    monkeypatch.setattr(deps.auth_service, "decode_token", lambda _: {
        "sub": "nurse-a", "role": "nurse", "uid": 17, "rev": 4,
    })
    monkeypatch.setattr(deps.user_repository, "get_session_user", lambda uid: account)
    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(_credentials("old-token"))
    assert exc.value.status_code == 401


def test_legacy_token_requires_new_login(monkeypatch):
    monkeypatch.setattr(deps.auth_service, "decode_token", lambda _: {"sub": "doctor-a", "role": "doctor"})
    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(_credentials("legacy-token"))
    assert exc.value.status_code == 401
