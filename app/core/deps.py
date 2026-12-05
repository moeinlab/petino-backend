from collections.abc import Awaitable, Callable
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import User
from app.core.security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail={"detail": "UNAUTHORIZED", "code": "UNAUTHORIZED"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("type") != "access":
            raise ValueError("wrong token type")
        user_id = int(str(payload.get("sub")))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail={"detail": "UNAUTHORIZED", "code": "UNAUTHORIZED"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail={"detail": "UNAUTHORIZED", "code": "UNAUTHORIZED"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=401,
            detail={"detail": "USER_INACTIVE", "code": "USER_INACTIVE"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    # End the read-only auth transaction so service-layer transactions can begin cleanly.
    await db.commit()
    return user


def require_role(*roles: str) -> Callable[..., Awaitable[User]]:
    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=403,
                detail={"detail": "FORBIDDEN", "code": "FORBIDDEN"},
            )
        return user

    return checker
