from sqlmodel import Session, select, col, and_
from sqlalchemy import desc, text
from sqlalchemy.orm import aliased
from typing import List, Any, Sequence
from app.schema.comment import(
     CommentCreate, CommentRead
)
from app.models.document import Comment
from app.models.document import Document, DocumentVersion
from app.models.user import User
from app.models.organization import Organization, OrganizationMember, Department
import uuid

def create_comment(
        session: Session, 
        obj_in: CommentCreate, 
        user_id: uuid.UUID, 
        revision_id: uuid.UUID
) -> Comment:
     data = obj_in.model_dump()
     data["parent_id"] = data.pop("comment_id", None)
     data.update({"user_id": user_id, "revision_id": revision_id})
    
    # 2. Initialize the DB object
     db_obj = Comment(**data)
     session.add(db_obj)
     session.commit()
     session.refresh(db_obj) # This fetches the created_at/updated_at from the DB
     return CommentRead.model_validate(db_obj)

# def get_threaded_comments(session: Session, revision_id: uuid.UUID) -> List[Comment]:
#         """
#         Fetches all comments and organizes them into a tree (Parent -> Replies).
#         """
#         # 1. Get all comments for this version
#         statement = (
#             select(Comment)
#             .where(Comment.revision_id == revision_id)
#             .order_by(Comment.created_at.asc())
#         )
#         results = session.exec(statement).all()
        
#         # 2. Build the tree
#         comment_map = {c.id: c for c in results}
#         root_comments = []
        
#         for c in results:
#             if c.parent_id is None:
#                 root_comments.append(c)
#             # SQLAlchemy relationships will handle the .replies mapping
        
#         return root_comments

# def get_threaded_comments(session: Session, revision_id: uuid.UUID) -> List[CommentRead]:
#     statement = (
#         select(Comment)
#         .where(Comment.revision_id == revision_id)
#         .order_by(Comment.created_at.asc())
#     )
#     results = session.exec(statement).all()
    
#     # 1. Map to Pydantic. Pydantic will now ignore the 'replies' relationship 
#     # because it doesn't have a field named 'replies' anymore.
#     comment_map = {c.id: CommentRead.model_validate(c) for c in results}
#     root_comments = []
    
#     # 2. Build the tree
#     for c_id, c_read in comment_map.items():
#         if c_read.parent_id is None:
#             root_comments.append(c_read)
#         else:
#             parent = comment_map.get(c_read.parent_id)
#             if parent:
#                 # Append to our renamed internal list
#                 parent.child_replies.append(c_read)
    
#     return root_comments
def get_threaded_comments(session: Session, revision_id: uuid.UUID) -> List[CommentRead]:
    # 1. Fetch comments and user details in one query
    statement = (
        select(Comment, User.full_name, User.role)
        .join(User, Comment.user_id == User.id, isouter=True)
        .where(Comment.revision_id == revision_id)
        .order_by(Comment.created_at.asc())
    )
    results = session.exec(statement).all()
    
    # 2. Map to Pydantic and inject metadata
    comment_map = {}
    for comment_obj, full_name, role in results:
        c_read = CommentRead.model_validate(comment_obj)
        c_read.author = full_name
        # Convert enum to string if necessary
        c_read.author_role = role.value if hasattr(role, "value") else str(role)
        comment_map[c_read.id] = c_read
    
    root_comments = []
    
    # 3. Build the tree structure using child_replies
    for c_read in comment_map.values():
        if c_read.parent_id is None:
            root_comments.append(c_read)
        else:
            parent = comment_map.get(c_read.parent_id)
            if parent:
                parent.child_replies.append(c_read)
            else:
                # Fallback: if parent isn't in this revision, treat as root
                root_comments.append(c_read)
    
    return root_comments

def toggle_resolution(session: Session, comment_id: uuid.UUID, resolved: bool) -> Comment:
        db_obj = session.get(Comment, comment_id)
        if not db_obj:
            return None
        db_obj.is_resolved = resolved
        session.add(db_obj)
        session.commit()
        session.refresh(db_obj)
        return db_obj

def get_document_comments_for_export(
    session: Session, 
    document_id: uuid.UUID
) -> Sequence[Any]:
    """Retrieves flattened comment data with user, dept, and parent context."""
    ParentComment = aliased(Comment)

    statement = (
        select(
            Document.reference_number,
            User.full_name,
            Department.name.label("dept_name"),
            Organization.name.label("org_name"),
            ParentComment.comment.label("parent_text"),
            Comment.comment,
            Comment.is_resolved,
            Comment.created_at
        )
        .join(DocumentVersion, Comment.revision_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .join(User, Comment.user_id == User.id)
        # Bridge User to Org/Dept via OrganizationMember
        .outerjoin(OrganizationMember, User.id == OrganizationMember.user_id)
        .outerjoin(Department, OrganizationMember.department_id == Department.id)
        .outerjoin(Organization, OrganizationMember.organization_id == Organization.id)
        # Self-join for parent text
        .outerjoin(ParentComment, Comment.parent_id == ParentComment.id)
        .where(Document.id == document_id)
        .order_by(Comment.created_at.asc())
    )
    
    return session.exec(statement).all()

def get_user_participated_threads(
    session: Session, 
    revision_id: uuid.UUID, 
    target_user_id: uuid.UUID
) -> List[CommentRead]:
    
    query = text("""
    WITH RECURSIVE 
    user_nodes AS (
        SELECT id, parent_id FROM comment 
        WHERE user_id = :u_id AND revision_id = :r_id
    ),
    ancestors AS (
        SELECT id, parent_id FROM user_nodes
        UNION
        SELECT c.id, c.parent_id FROM comment c
        INNER JOIN ancestors a ON c.id = a.parent_id
    ),
    full_threads AS (
        SELECT id, parent_id FROM comment WHERE id IN (SELECT id FROM ancestors WHERE parent_id IS NULL)
        UNION
        SELECT c.id, c.parent_id FROM comment c
        INNER JOIN full_threads ft ON c.parent_id = ft.id
    )
    -- Added the boolean check 'is_target' here
    SELECT c.*, u.full_name, u.role, (c.user_id = :u_id) as is_target
    FROM comment c
    JOIN "user" u ON c.user_id = u.id
    WHERE c.id IN (SELECT id FROM full_threads)
    ORDER BY c.created_at ASC;
    """)

    results = session.execute(query, {"u_id": target_user_id, "r_id": revision_id}).all()

    comment_map = {}
    for row in results:
        data = dict(row._mapping)
        role = data.pop('role')
        is_target = data.pop('is_target') # Extract the flag
        
        c_read = CommentRead.model_validate(data)
        c_read.author = data.get('full_name')
        c_read.author_role = role.value if hasattr(role, "value") else str(role)
        c_read.is_target = is_target # Set the flag
        c_read.child_replies = []
        comment_map[c_read.id] = c_read

    root_comments = []
    for c_read in comment_map.values():
        if c_read.parent_id is None or c_read.parent_id not in comment_map:
            root_comments.append(c_read)
        else:
            comment_map[c_read.parent_id].child_replies.append(c_read)
    return root_comments