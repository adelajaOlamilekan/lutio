from fastapi import APIRouter

from app.api.routes import (
    auth, users,
    project, organization, error_monitoring,
    celery, document, comment, utils, notification,
    analytics
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(project.router)
api_router.include_router(organization.router)
api_router.include_router(error_monitoring.router)
api_router.include_router(document.router)
api_router.include_router(celery.router)
api_router.include_router(comment.router)
api_router.include_router(notification.router)
api_router.include_router(analytics.router)
api_router.include_router(utils.router)


# if settings.ENVIRONMENT == "local":
#     api_router.include_router(private.router)
