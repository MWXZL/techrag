from typing import Annotated, Any
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import AppError
from backend.app.vectorstore.models import Principal

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Principal:
    if credentials is None:
        if settings.environment == "development":
            return Principal(user_id=settings.development_user_id, role="admin")
        raise _unauthorized("missing bearer token")

    try:
        claims: dict[str, Any] = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
        user_id = UUID(str(claims["sub"]))
        role = str(claims.get("role", "member"))
        if role not in {"admin", "member"}:
            raise ValueError("invalid role")
        group_ids = [UUID(str(value)) for value in claims.get("groups", [])]
    except (InvalidTokenError, KeyError, TypeError, ValueError) as error:
        raise _unauthorized("invalid bearer token") from error
    return Principal(user_id=user_id, role=role, group_ids=group_ids)  # type: ignore[arg-type]


def _unauthorized(message: str) -> AppError:
    return AppError(
        code="UNAUTHORIZED",
        message=message,
        status_code=401,
    )
