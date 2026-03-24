from collections.abc import Generator
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.models.user import User
from app.schema.auth import TokenPayload
from app.core.enums.access_control import Resource, Action
from app.core.access_engine.access_control import check_permission
from app.crud import project as project_crud
from app.crud import organization as org_crud
import uuid
from app.core.enums.user import UserRole
import pusher
from app.core.redis import redis_client
from redis import Redis

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_redis() -> Generator[Redis, None, None]:
    yield redis_client

RedisDep = Annotated[Redis, Depends(get_redis)]

pusher_client = pusher.Pusher(
    app_id=settings.SOKETI_APP_ID,
    key=settings.SOKETI_APP_KEY,
    secret=settings.SOKETI_APP_SECRET,
    host=settings.SOKETI_HOST,
    port=settings.SOKETI_PORT,
    ssl=settings.SOKETI_USE_SSL,
)

def channel_transmittal(tid: uuid.UUID) -> str:
    return f"private-transmittal-{tid}"

def channel_version(vid: uuid.UUID) -> str:
    return f"private-docver-{vid}"

def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except (InvalidTokenError, ValidationError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Could not validate credentials",
        )
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.is_verified:
        raise HTTPException(status_code=400, detail="Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_superuser(current_user: CurrentUser) -> User:
    if not current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="The user doesn't have enough privileges"
        )
    return current_user

def require_permission(resource: Resource, action: Action):
    def dependency(user: CurrentUser):
        if not check_permission(user=user, resource=resource, action=action):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return user
    return dependency

def require_project_permission(resource: Resource, action: Action):
    async def dependency(
        project_id: uuid.UUID,
        session: SessionDep,
        user: CurrentUser,
    ):
        project = project_crud.get_project_by_id(session=session, project_id=project_id)

        if project is None:
                raise HTTPException(status_code=404, detail="Project not found")
        
        ctx = {"project_id": project_id, "project": project}

        if not check_permission(
            user=user,
            resource=resource,
            action=action,
            ctx=ctx,
            session=session,
        ):
            print("Error: Require project permission")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return user

    return dependency

def require_project_organization_permission(resource: Resource, action: Action):
    async def dependency(
        project_id: uuid.UUID,
        organization_id: uuid.UUID,
        session: SessionDep,
        user: CurrentUser,
    ):
        project = project_crud.get_project_by_id(session=session, project_id=project_id, user=user)
        if not project:
            raise HTTPException(status_code=404, detail="Project not found")

        organization = org_crud.get_organization_by_id(session=session, organization_id=organization_id, user=user)
        if not organization:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
        
        ctx = {"project": project, "organization": organization}

        if not check_permission(
            user=user,
            resource=resource,
            action=action,
            ctx=ctx,
            session=session,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return user

    return dependency