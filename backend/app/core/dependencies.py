from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_db
from .security import decode_token

_bearer = HTTPBearer()


async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
):
    from app.modules.auth.models import User

    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(creds.credentials)
        user_id: str = payload.get("sub")
        # Un refresh token no sirve para llamar a la API. Los tokens emitidos antes de
        # v2.3.0 no traen `type`: se rechazan y el cliente renueva solo con su refresh.
        if not user_id or payload.get("type") != "access":
            raise exc
    except JWTError:
        raise exc

    result = await db.execute(
        select(User).where(User.id == user_id, User.is_active.is_(True))
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise exc

    from .observability import set_sentry_user
    from .logging_config import set_log_user
    set_sentry_user(user.id, user.username, user.role.value)
    set_log_user(user.id, user.username, user.role.value)
    return user


def require_role(roles: list[str]):
    async def _check(user=Depends(get_current_user)):
        if user.role.value not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return user

    return _check
