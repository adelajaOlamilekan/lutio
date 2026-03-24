from sqlmodel import func, select, and_
from fastapi import APIRouter, Depends
from typing import Dict, Any
from app.api.deps import SessionDep, CurrentUser
from app.models.document import (
    Document, DocumentAccessGrant, DocumentState
)
from app.schema.analytics import (
    AnalyticsTaskedToMe
)
from datetime import datetime, timezone, timedelta
from typing import List
from app.schema.document import DocumentViewResponse
from app.models.document import DocumentViewLog, DocumentVersionStateHistory
from sqlmodel import desc
from sqlalchemy import func, case, desc, select, Interval
from datetime import datetime, timezone, timedelta

router = APIRouter(prefix="/analytics", tags=["Analytics"])

@router.get("/documents", response_model=AnalyticsTaskedToMe)
async def get_document_statistics(
    *,
    session: SessionDep,
    current_user: CurrentUser
):
    # 1. Define the "24-hour" threshold
    threshold_time = datetime.now(timezone.utc) - timedelta(hours=24)
    
    # 2. Base Query: Active access grants for the current user
    base_stmt = (
        select(Document)
        .join(DocumentAccessGrant, Document.id == DocumentAccessGrant.document_id)
        .where(
            DocumentAccessGrant.receiver_id == current_user.id,
            DocumentAccessGrant.is_active == True,
            DocumentAccessGrant.revoked_at == None,
            Document.is_deleted == False
        )
    )

    # 3. Total Assigned (Total shared with me)
    total_stmt = select(func.count()).select_from(base_stmt.subquery())
    assigned_to_me = session.exec(total_stmt).one() or 0

    # 4. Completed (State is AFC)
    completed_stmt = select(func.count()).select_from(
        base_stmt.where(Document.current_document_state == DocumentState.AFC).subquery()
    )
    completed = session.exec(completed_stmt).one() or 0

    # 5. Overdue (Granted > 24hrs ago AND not AFC)
    # We filter specifically by the 'granted_at' column in the join
    overdue_stmt = select(func.count()).select_from(
        base_stmt.where(
            and_(
                DocumentAccessGrant.granted_at < threshold_time,
                Document.current_document_state != DocumentState.AFC
            )
        ).subquery()
    )
    overdue = session.exec(overdue_stmt).one() or 0

    # 6. Pending (Total - Completed)
    pending = assigned_to_me - completed

    return AnalyticsTaskedToMe(
        assigned_to_me=assigned_to_me,
        pending=pending,
        completed=completed,
        overdue=overdue
    )


@router.get("/recently-viewed", response_model=List[DocumentViewResponse])
async def get_recently_viewed(
    session: SessionDep,
    current_user: CurrentUser
):
    now = datetime.now(timezone.utc)
    
    # 1. Subquery for the latest progress percent per document
    latest_history = (
        select(
            DocumentVersionStateHistory.document_id,
            DocumentVersionStateHistory.progress_percent
        )
        .distinct(DocumentVersionStateHistory.document_id)
        .order_by(
            DocumentVersionStateHistory.document_id, 
            desc(DocumentVersionStateHistory.created_at)
        )
    ).subquery()

    # 2. Main Query with SQL logic for Elapsed Time and Criticality
    stmt = (
        select(
            Document,
            func.max(DocumentViewLog.viewed_at).label("last_viewed"),
            # SQL logic: Time elapsed since granted_at
            (now - DocumentAccessGrant.granted_at).label("elapsed_interval"),
            # SQL logic: Mapping progress_percent to Criticality strings
            case(
                (latest_history.c.progress_percent <= 30, "Urgent"),
                (latest_history.c.progress_percent <= 60, "High"),
                (latest_history.c.progress_percent <= 80, "Medium"),
                else_="None"
            ).label("criticality"),
            func.coalesce(latest_history.c.progress_percent, 0).label("progress_count")
        )
        .join(DocumentViewLog, Document.id == DocumentViewLog.document_id)
        .join(DocumentAccessGrant, Document.id == DocumentAccessGrant.document_id)
        .outerjoin(latest_history, Document.id == latest_history.c.document_id)
        .where(
            DocumentViewLog.user_id == current_user.id,
            DocumentAccessGrant.receiver_id == current_user.id,
            Document.is_deleted == False
        )
        .group_by(
            Document.id, 
            DocumentAccessGrant.granted_at, 
            latest_history.c.progress_percent
        )
        .order_by(desc(func.max(DocumentViewLog.viewed_at)))
        .limit(10)
    )

    results = session.exec(stmt).all()
    response = []

    for row in results:
        # 3. Format Interval as DD:HH:MM:SS
        # row.elapsed_interval is a Python timedelta object
        td = row.elapsed_interval
        days = td.days
        hours, rem = divmod(td.seconds, 3600)
        minutes, seconds = divmod(rem, 60)
        
        # Format with leading zeros for days and time
        active_time_str = f"{days:02d}:{hours:02d}:{minutes:02d}:{seconds:02d}"

        response.append({
            "id": row.Document.id,
            "name": row.Document.file_name,
            "reference_number": row.Document.reference_number,
            "progress_count": row.progress_count,
            "active_time": active_time_str,
            "criticality": row.criticality,
            "viewed_at": row.last_viewed
        })

    return response