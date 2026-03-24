import sentry_sdk
from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.middleware.cors import CORSMiddleware

from app.api.main import api_router
from app.core.config import settings
import asyncio

# from contextlib import asynccontextmanager
# from app.core.queue.rabbitmq import rabbitmq

def custom_generate_unique_id(route: APIRoute) -> str:
    return f"{route.tags[0]}-{route.name}"


if settings.SENTRY_DSN and settings.ENVIRONMENT != "local":
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), enable_tracing=True, send_default_pii=True,)


# @asynccontextmanager
# async def lifespan(app: FastAPI):
#     for attempt in range(60):
#         try:
#             await rabbitmq.connect()
#             break
#         except Exception as e:
#             print(f"RabbitMQ connect failed (attempt {attempt+1}/60): {e}")
#             await asyncio.sleep(2)
#     yield
#     await rabbitmq.close()

app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    generate_unique_id_function=custom_generate_unique_id
    # lifespan=lifespan
)

# Set all CORS enabled origins
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

app.include_router(api_router, prefix=settings.API_V1_STR)



