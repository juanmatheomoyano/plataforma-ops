"""Sesiones: separación access/refresh, compatibilidad con tokens previos y revocación."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwt

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_token
from app.modules.auth import service as auth_service
from app.modules.auth.models import RefreshToken, User, UserRole
from app.modules.users import service as users_service
from app.modules.users.schemas import ChangePassword

UID = uuid.uuid4()


def _user():
    return User(id=UID, username="u", email="u@test.local", hashed_password="x", role=UserRole.analista, is_active=True)


def _db(*resultados):
    """Sesión falsa: cada execute() devuelve el siguiente resultado."""
    db = AsyncMock()
    db.execute.side_effect = [MagicMock(scalar_one_or_none=MagicMock(return_value=r)) for r in resultados]
    return db


def _token_viejo():
    exp = datetime.now(timezone.utc) + timedelta(days=1)
    return jwt.encode({"sub": str(UID), "role": "analista", "exp": exp}, settings.JWT_SECRET_KEY, settings.JWT_ALGORITHM)


def _autenticar(token):
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    return asyncio.run(get_current_user(creds, _db(_user())))


def test_access_token_autentica():
    assert _autenticar(create_access_token(str(UID), "analista")).id == UID


@pytest.mark.parametrize("token", [create_refresh_token(str(UID), "analista"), _token_viejo()])
def test_refresh_o_token_sin_tipo_no_autentican(token):
    with pytest.raises(HTTPException) as e:
        _autenticar(token)
    assert e.value.status_code == 401


@pytest.mark.parametrize("token", [create_refresh_token(str(UID), "analista"), _token_viejo()])
def test_refresh_nuevo_y_viejo_renuevan(token):
    out = asyncio.run(auth_service.refresh(token, _db(RefreshToken(), _user())))
    assert decode_token(out["access_token"])["type"] == "access"


def test_access_token_no_renueva():
    with pytest.raises(HTTPException):
        asyncio.run(auth_service.refresh(create_access_token(str(UID), "analista"), _db(RefreshToken(), _user())))


def test_logout_revoca():
    guardado = RefreshToken(revoked=False)
    asyncio.run(auth_service.logout("t", _db(guardado)))
    assert guardado.revoked is True


def test_logins_simultaneos_generan_tokens_distintos():
    a, b = (hash_token(create_refresh_token(str(UID), "analista")) for _ in range(2))
    assert a != b


def test_reset_password_revoca_sesiones():
    db = _db(_user(), None)
    asyncio.run(users_service.reset_password(UID, ChangePassword(new_password="nueva"), db))
    sql = str(db.execute.await_args_list[1].args[0])
    assert sql.startswith("UPDATE refresh_tokens SET revoked") and "user_id" in sql
