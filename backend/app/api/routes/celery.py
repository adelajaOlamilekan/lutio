from fastapi import APIRouter, HTTPException
from celery.result import AsyncResult
from celery_app import celery_app 

router = APIRouter(prefix="/celery", tags=["Background Tasks"])

@router.get("/task-status/{task_id}")
async def get_task_status(task_id: str):
    """
    Get the status of a Celery task by its task ID.
    """
    # Use AsyncResult to check the task status
    task = AsyncResult(task_id, app=celery_app)

    if task.state == 'PENDING':
        return {"task_id": task_id, "status": "Task is still pending."}
    elif task.state == 'SUCCESS':
        return {"task_id": task_id, "status": "Task succeeded", "result": task.result}
    elif task.state == 'FAILURE':
        return {"task_id": task_id, "status": "Task failed", "error": str(task.result)}
    elif task.state == 'RETRY':
        return {"task_id": task_id, "status": "Task is retrying"}
    elif task.state == 'STARTED':
        return {"task_id": task_id, "status": "Task has started"}

    return {"task_id": task_id, "status": task.state}
