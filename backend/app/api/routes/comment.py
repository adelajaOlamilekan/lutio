import csv
import io
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from app.schema.comment import CommentCreate, CommentRead
import uuid
from app.api.deps import CurrentUser, SessionDep
from app.models.document import Comment, DocumentVersion, DocumentTransmittal
from app.crud import comment as comment_crud
from sqlmodel import select

router = APIRouter(prefix="/comments", tags=["Document Comments"])

@router.post("/version/{version_id}", response_model=CommentRead)
async def post_new_comment_or_reply(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    version_id: uuid.UUID,
    comment_in: CommentCreate
):
    """Post a markup (if parent_id is null) or a reply."""
    # Check if parent exists if providing parent_id
    if comment_in.comment_id:
        parent = session.get(Comment, comment_in.comment_id)
        if not parent:
            raise HTTPException(status_code=404, detail="Parent comment not found")

    return comment_crud.create_comment(session, comment_in, current_user.id, version_id)

    # # Refresh to ensure all attributes and the empty 'replies' list are ready
    # session.refresh(new_comment)

    # # Convert to Pydantic object manually to see EXACTLY where it fails
    # try:
    #     return CommentRead.model_validate(new_comment)
    # except Exception as e:
    #     print(f"Validation Error Detail: {e}")
    #     raise HTTPException(status_code=500, detail="Serialization failed")

from typing import Optional
@router.get("/version/{version_id}/threads", response_model=list[CommentRead])
async def get_version_comment_threads(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    version_id: uuid.UUID,
    user_id: Optional[uuid.UUID] = None
):
    if user_id:
        # Complex recursive view with highlighting
        return comment_crud.get_user_participated_threads(
            session=session, 
            revision_id=version_id, 
            target_user_id=user_id
        )
    
    """Get all comments for a version organized as conversation threads."""
    return comment_crud.get_threaded_comments(session, version_id)


@router.patch("/{comment_id}/resolve", response_model=CommentRead)
async def resolve_comment_thread(
    *,
    session: SessionDep,
    comment_id: uuid.UUID,
    resolved: bool = Query(True)
):
    """Mark a comment or reply as resolved/unresolved."""
    updated = comment_crud.toggle_resolution(session, comment_id, resolved)
    if not updated:
        raise HTTPException(status_code=404, detail="Comment not found")
    return updated


# @router.get("/document/{document_id}/export-csv")
# async def export_all_document_comments(
#     *,
#     session: SessionDep,
#     document_id: uuid.UUID
# ):
#     """Export every comment ever made on any version of this document."""
#     statement = (
#         select(Comment, DocumentVersion.version_code)
#         .join(DocumentVersion, Comment.revision_id == DocumentVersion.id)
#         .where(DocumentVersion.document_id == document_id)
#         .order_by(DocumentVersion.version, Comment.created_at)
#     )
#     results = session.exec(statement).all()

#     output = io.StringIO()
#     writer = csv.writer(output)
#     writer.writerow(["Version", "ID", "Parent_ID", "User_ID", "Comment", "Resolved", "Created_At"])

#     for c, v_code in results:
#         writer.writerow([
#             v_code, c.id, c.parent_id or "ROOT", c.user_id, 
#             c.comment, c.is_resolved, c.created_at.isoformat()
#         ])

#     output.seek(0)
#     return StreamingResponse(
#         iter([output.getvalue()]),
#         media_type="text/csv",
#         headers={"Content-Disposition": f"attachment; filename=comment_log_{document_id}.csv"}
#     )

from datetime import datetime
@router.get("/document/{document_id}/export-csv")
async def export_all_document_comments(
    *,
    session: SessionDep,
    document_id: uuid.UUID
):
    """Export every comment made on a document into a CSV file."""
    
    # 1. Fetch data from CRUD
    rows = comment_crud.get_document_comments_for_export(session, document_id)
    
    if not rows:
        # Optional: return empty CSV or 404. Let's return empty CSV with headers.
        raise HTTPException(status_code=404, detail="No comment for this document")

    # 2. Write to CSV Buffer
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Header Row
    writer.writerow([
        "Document Ref", "User Name", "Department", 
        "Organization", "Parent Comment", "Comment", 
        "Resolved", "Created At"
    ])

    # Data Rows
    for row in rows:
        writer.writerow([
            row.reference_number,
            row.full_name,
            row.dept_name or "N/A",
            row.org_name or "N/A",
            row.parent_text or "None",
            row.comment,
            row.is_resolved,
            row.created_at.strftime("%Y-%m-%d %H:%M:%S")
        ])

    output.seek(0)
    
    # 3. Return as a Downloadable File
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename = f"{rows[0].reference_number}_{timestamp}.csv"
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )