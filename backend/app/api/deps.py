from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User
from app.services.progress import resolve_timezone

bearer = HTTPBearer(auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def current_user(db: DB, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Not signed in or session expired", headers={"WWW-Authenticate": "Bearer"}
    )
    if credentials is None:
        raise unauthorized
    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise unauthorized
    return user


def user_timezone(x_timezone: Annotated[str | None, Header()] = None) -> ZoneInfo:
    """The browser sends its IANA zone (e.g. Asia/Kolkata) so streaks roll over at the user's midnight."""
    return resolve_timezone(x_timezone)


CurrentUser = Annotated[User, Depends(current_user)]
UserTZ = Annotated[ZoneInfo, Depends(user_timezone)]
