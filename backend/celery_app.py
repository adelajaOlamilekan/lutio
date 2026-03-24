# import os
# from celery import Celery

# # 1. Initialize the Celery instance
# # Note: Using the name of the file (celery_app) as the variable name 
# # matches what your Dockerfile CMD expects: "backend.celery_app"
# celery_app = Celery(
#     "lutio_api",
#     broker=os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0"),
#     backend=os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/0")
# )

# # 2. Configuration updates
# celery_app.conf.update(
#     task_serializer='json',
#     accept_content=['json'],  # Important for security
#     result_serializer='json',
#     timezone='UTC',
#     enable_utc=True,
# )

# # 3. Auto-discover tasks
# # By passing "backend", Celery looks for a file named 'tasks.py' inside the backend folder.
# # We use 'force=True' to ensure it registers even if the module was already loaded.
# celery_app.autodiscover_tasks(["backend"], force=True)

import os
from celery import Celery

celery_app = Celery(
    "lutio_api",
    broker=os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0"),
    backend=os.getenv("CELERY_RESULT_BACKEND", "redis://redis:6379/0"),
    include=["tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)