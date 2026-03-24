import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional
import uuid

import emails  # type: ignore
import jwt
from jinja2 import Template
from jwt.exceptions import InvalidTokenError

from app.core import security
from app.core.config import settings
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

import secrets
from app.core.enums.common import Case
from app.core.enums.user import UserRole
from fastapi import Request, UploadFile
from app.core.enums.document import ReviewCode, DocumentState
from app.core.constants import NOTIFICATION_REDIS_KEY
from app.models.notification import Notification
from sqlmodel import Session
from redis import Redis

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("email")

s3 = boto3.client(
    "s3",
    region_name=settings.AWS_REGION,
    config=Config(
        region_name=settings.AWS_REGION,
        signature_version='s3v4',
        s3={'addressing_style': 'virtual'}
    )

)

@dataclass
class EmailData:
    html_content: str
    subject: str


def render_email_template(*, template_name: str, context: dict[str, Any]) -> str:
    template_str = (
        Path(__file__).parent / "email_templates" / "build" / template_name
    ).read_text()
    html_content = Template(template_str).render(context)
    return html_content


def send_email(
    *,
    email_to: str,
    subject: str = "",
    html_content: str = "",
) -> None:
    logger.info("Starting email sending")
    logger.info(email_to, subject, html_content)
    assert settings.emails_enabled, "no provided configuration for email variables"
    message = emails.Message(
        subject=subject,
        html=html_content,
        mail_from=(settings.EMAILS_FROM_NAME, settings.EMAILS_FROM_EMAIL),
    )
    logger.info("Message prepared")
    smtp_options = {"host": settings.SMTP_HOST, "port": settings.SMTP_PORT}
    if settings.SMTP_TLS:
        smtp_options["tls"] = True
    elif settings.SMTP_SSL:
        smtp_options["ssl"] = True
    if settings.SMTP_USER:
        smtp_options["user"] = settings.SMTP_USER
    if settings.SMTP_PASSWORD:
        smtp_options["password"] = settings.SMTP_PASSWORD
    logger.info("Ready to send mail")

    # rendered_message = message.render()

    logger.info("Rendered email:")
    # print("\n====== EMAIL MIME START ======\n")
    # print(message.as_string())
    # print("\n====== EMAIL MIME END ======\n")

    try:
        response = message.send(to=email_to, smtp=smtp_options)
        logger.info(f"send email result: {response}")
    except Exception:
        logger.exception("Email send failed to=%s", email_to)
        raise


def generate_test_email(email_to: str) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} - Test email"
    html_content = render_email_template(
        template_name="test_email.html",
        context={"project_name": settings.PROJECT_NAME, "email": email_to},
    )
    return EmailData(html_content=html_content, subject=subject)


def generate_reset_password_email(email_to: str, username: str, token: str) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} - Password recovery for user {username}"
    link = f"{settings.FRONTEND_HOST}/{settings.FRONTEND_RESET_URL}?token={token}"
    html_content = render_email_template(
        template_name="reset_password.html",
        context={
            "project_name": settings.PROJECT_NAME,
            "username": username,
            "email": email_to,
            "valid_hours": settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS,
            "link": link,
        },
    )
    return EmailData(html_content=html_content, subject=subject)


def generate_new_account_email(
    email_to: str, username: str, password: str
) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} - New account for user {username}"
    html_content = render_email_template(
        template_name="new_account.html",
        context={
            "project_name": settings.PROJECT_NAME,
            "username": username,
            "password": password,
            "email": email_to,
            "link": settings.FRONTEND_HOST,
        },
    )
    return EmailData(html_content=html_content, subject=subject)

def generate_signup_otp_email(
    email_to: str, fullname: str, otp: str
) -> EmailData:
    project_name = settings.PROJECT_NAME
    subject = f"{project_name} - Signup OTP for {fullname}"
    html_content = render_email_template(
        template_name="new_account.html",
        context={
            "project_name": settings.PROJECT_NAME,
            "username": fullname,
            # "password": password,
            "email": email_to,
            # "link": settings.FRONTEND_HOST,
            "otp": otp,
            "otp_ttl_minutes": settings.OTP_TTL_MINUTES
        },
    )
    return EmailData(html_content=html_content, subject=subject)

def generate_project_invite_email(*, email_to: str, username: str = None, role:str = None, project_name: str, invite_url: str) -> EmailData:
    subject = f"{project_name} - INVITE TO JOIN {project_name} ON LUTIO "
    html_content = render_email_template(
        template_name="project_invite.html",
        context={
            "project_name": project_name,
            "role": role,
            # "username": username,
            # "password": password,
            "email": email_to,
            "invite_url": invite_url,
            "invite_expires_ttl": settings.INVITE_TOKEN_TTL_DAYS
        },
    )
    return EmailData(html_content=html_content, subject=subject)   

def generate_password_reset_token(email: str) -> str:
    delta = timedelta(hours=settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS)
    now = datetime.now(timezone.utc)
    expires = now + delta
    exp = expires.timestamp()
    encoded_jwt = jwt.encode(
        {"exp": exp, "nbf": now, "sub": email},
        settings.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )
    return encoded_jwt


def verify_password_reset_token(token: str) -> str | None:
    try:
        decoded_token = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        return str(decoded_token["sub"])
    except InvalidTokenError:
        return None

def stream_to_s3(file: UploadFile, s3_key: str):
    s3.upload_fileobj(
        file.file,           
        settings.ASSETS_BUCKET,
        s3_key,
        ExtraArgs={"ContentType": file.content_type}
    )
    
def upload_to_s3(bucket: str, key: str, data: bytes, content_type: str) -> str:
    s3.put_object(Bucket=bucket, Key=key, Body=data, ContentType=content_type)

    return f"s3://{bucket}/{key}"

def get_object_from_s3(bucket: str, key: str, expiration_time: int = None)->str:
    return s3.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": bucket,
            "Key": key,
        },
        ExpiresIn=expiration_time or settings.BUCKET_URL_TTL,
    )

def generate_project_number() -> str:
    # 8 digit zero padded value
    return f"{secrets.randbelow(10**8):08d}"

def download_from_s3(bucket: str, key: str) -> bytes:
    """
    Downloads an object from S3 and returns the raw bytes.
    """
    # s3_client = boto3.client(
    #     "s3",
    #     aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
    #     aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    #     region_name=settings.AWS_REGION,
    # )

    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        # .read() converted the StreamingBody into raw bytes
        return response["Body"].read()
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        if error_code == "404":
            logger.error(f"S3 object not found: s3://{bucket}/{key}")
        else:
            logger.exception(f"Unexpected S3 error downloading {key}")
        return None
    except Exception as e:
        logger.exception(f"Failed to read S3 body for {key}: {e}")
        return None
    
def convert_text_case(word: str, case: Case) -> str:
    if case == Case.TITLE:
        return word.title()
    elif case == Case.LOWER:
        return word.lower()
    elif case == Case.UPPER:
        return word.upper()

import hashlib

def generate_token() -> str:
    return secrets.token_urlsafe(32)

def hash_token(token: str, *, pepper: str = settings.OTP_PEPPER) -> str:
    payload = f"{pepper}:{token}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def invite_expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=settings.INVITE_TOKEN_TTL_DAYS)


def get_prev_next_page_num(page, total_pages):
    prev_page_num: Optional[int] = page - 1 if page > 1 else None
    next_page_num: Optional[int] = page + 1 if page < total_pages else None
    return prev_page_num,next_page_num

# Build URLs (null if none)
def build_url(
    *,
    request: Request,
    endpoint_func_name: str,
    path_params: dict[str, Any] | None = None,
    query_params: dict[str, Any] | None = None,
    keep_existing_query: bool = False,
) -> str:
    """
    Generic URL builder for pagination and filters.

    Args:
        request: FastAPI request object
        endpoint: FastAPI route name (name="...")
        path_params: parameters for path (e.g. project_id)
        query_params: query params to append (?page=2&status=active)
        keep_existing_query: preserve original request query params

    Returns:
        Fully constructed URL string
    """

    path_params = path_params or {}
    query_params = query_params or {}

    # Remove None values automatically
    query_params = {k: v for k, v in query_params.items() if v is not None}

    # Build base URL
    url = request.url_for(endpoint_func_name, **{k: str(v) for k, v in path_params.items()})

    # Preserve original query params if requested
    if keep_existing_query:
        merged = dict(request.query_params)
        merged.update(query_params)
        return str(url.include_query_params(**merged))

    return str(url.include_query_params(**query_params))

def generate_document_reference(project_id: str = None, document_type: str= None) -> str:
    """
    Generate a unique reference number for a document based on project_id and document type.
    
    Args:
        project_id (str): The unique identifier for the project.
        document_type (str): The type of the document (e.g., "Invoice", "Contract", etc.)
    
    Returns:
        str: A unique reference number for the document.
    """
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")  
    
    document_uuid = str(uuid.uuid4())[:8] 
    
    reference_number = f"{timestamp}-{document_uuid}"
    
    return reference_number

# s3 = boto3.client("s3")

# def upload_bytes_to_s3(*, bucket: str, key: str, data: bytes, content_type: str = "text/csv") -> str:
#     try:
#         s3.put_object(
#             Bucket=bucket,
#             Key=key,
#             Body=data,
#             ContentType=content_type,
#         )
#     except ClientError as e:
#         raise RuntimeError(f"S3 put_object failed: {e}") from e

#     return f"s3://{bucket}/{key}"

from pdf2image import convert_from_bytes
from io import BytesIO
from docx2pdf import convert
import tempfile

def generate_pdf_thumbnail(file_content: bytes) -> BytesIO:
    """
    Generates a thumbnail from the first page of a PDF and returns it as a byte stream.
    """
    # Convert the file content (in-memory PDF bytes) to an image
    images = convert_from_bytes(file_content, first_page=1, last_page=1)
    
    # Get the first image (first page of the PDF)
    thumbnail = images[0]
    
    # Create a BytesIO object to hold the image data
    img_byte_arr = BytesIO()
    
    # Save the image to the byte stream as PNG
    thumbnail.save(img_byte_arr, format="PNG")
    
    # Reset the stream position to the beginning
    img_byte_arr.seek(0)
    
    # Return the byte stream containing the PNG thumbnail
    return img_byte_arr


def generate_docx_thumbnail(docx_file_path: str) -> BytesIO:
    """
    Converts DOCX to PDF and generates a thumbnail from the first page of the PDF.
    """
    temp_pdf_path = tempfile.mktemp(suffix=".pdf")
    convert(docx_file_path, temp_pdf_path)  # Convert DOCX to PDF

    # Generate a thumbnail from the first page of the PDF
    images = convert_from_path(temp_pdf_path, first_page=1, last_page=1)
    thumbnail = images[0]
    img_byte_arr = BytesIO()
    thumbnail.save(img_byte_arr, format="PNG")
    img_byte_arr.seek(0)  # Reset the stream position to the beginning
    return img_byte_arr

import re

def safe_slug(text: str) -> str:
    text = text.strip().replace(" ", "_")
    text = re.sub(r"[^A-Za-z0-9_\-]", "", text)
    return text[:80] if text else "UNTITLED"

class DocumentEngine:

    # Palettes with 5 levels of intensity
    STATE_PALETTES = {
        "ifr": ["#FEE2E2", "#FCA5A5", "#EF4444", "#B91C1C", "#7F1D1D"], # Reds
        "ifa": ["#DBEAFE", "#93C5FD", "#3B82F6", "#1D4ED8", "#1E3A8A"], # Blues
        "afc": ["#D1FAE5", "#6EE7B7", "#10B981", "#047857", "#064E3B"], # Greens
    }

    @staticmethod
    def get_state_progress(state: str | DocumentState | None) -> int:
        """
        Calculates progress percentage based on state.
        No state: 30%, IFR: 60%, IFA: 80%, AFC: 100%
        """
        if not state:
            return 30
        
        state_key = state.value.lower() if hasattr(state, 'value') else state.lower()
        
        mapping = {
            "ifr": 60,
            "ifa": 80,
            "afc": 100
        }
        
        return mapping.get(state_key, 30)
    
    @staticmethod
    def get_state_color(state: str | DocumentState | None, version_code: str | None) -> str:
        """
        Returns a hex color based on the state and the revision number.
        Returns default gray if state or version_code is None.
        """
        # 1. Guard against None values
        if state is None or version_code is None:
            return "#9CA3AF"  # Standard Default Gray

        # 2. Extract state key (handle Enum or String)
        state_key = state.value.lower() if hasattr(state, 'value') else state.lower()
        
        # 3. Get the specific palette or the default gray as a list
        shades = DocumentEngine.STATE_PALETTES.get(state_key, ["#9CA3AF"]) 
        
        try:
            # 4. Extract digits from version_code (e.g., 'R05' -> 5)
            numeric_part = ''.join(filter(str.isdigit, version_code))
            intensity = int(numeric_part) if numeric_part else 1
        except (ValueError, TypeError):
            intensity = 1

        # 5. Map intensity to index (R01 = index 0) and clamp to max palette depth
        index = min(max(1, intensity) - 1, len(shades) - 1)
        
        return shades[index]
    
    @staticmethod
    def get_doc_reference_number(discipline: str, doc_type: str, sender_org_code:str, sequence: str) -> str:
        return f"OWNER_NMHIRP-{sender_org_code.upper()}-{discipline.upper()}-{doc_type.upper()}-{sequence}"

    @staticmethod
    def formal_name(base_id: str, version_code: str, title: str) -> str:
        # You can drop title from the identity if you prefer.
        return f"{base_id}_{version_code}_{safe_slug(title)}"

    @staticmethod
    def next_revision(last_version: str | None, last_review_code: int | None) -> str:
        """
        Simple but consistent rules:
        - no last -> R01
        - review_code == 3 -> increment within series (Rxx or Axx)
        - review_code in {1,2} and last startswith R -> A01
        - review_code in {1,2} and last startswith A -> A{+1}  (extendable)
        """
        if not last_version:
            return "R01"

        prefix = last_version[0]
        num = int(last_version[1:])

        if last_review_code == 3:
            return f"{prefix}{num+1:02d}"

        if last_review_code in (1, 2):
            if prefix == "R":
                return "A01"
            if prefix == "A":
                return "C01"

        # fallback: conservative increment
        return f"{prefix}{num+1:02d}"
    
    def map_review_to_state(current_state:DocumentState, review_code: ReviewCode) -> DocumentState:
        """
        Returns the resulting document_state AFTER PM sets review code on current version.
        """
        if current_state == DocumentState.IFR:
            return DocumentState.IFR if review_code == ReviewCode.THREE else DocumentState.IFA

        if current_state == DocumentState.IFA:
            return DocumentState.IFA if review_code == ReviewCode.THREE else DocumentState.AFC

        if current_state == DocumentState.AFC:
            # Stays AFC regardless
            return DocumentState.AFC

        # safe fallback
        return current_state

def notify_user(
    session: Session, 
    redis: Redis, 
    receiver_id: uuid.UUID, 
    title: str, 
    message: str, 
    link: str = None
):
    # 1. Persistent Record (Postgres)
    notification = Notification(
        receiver_id=receiver_id,
        title=title,
        message=message,
    )
    session.add(notification)
    session.flush()

    # 2. Fast Counters (Redis - Write-Through Strategy)
    # Rationale: We update immediately on write so the 'unread' badge is always accurate.
    redis_key = f"{NOTIFICATION_REDIS_KEY}:{receiver_id}"
    redis.hincrby(redis_key, "unread_count", 1)
    redis.hincrby(redis_key, "total_count", 1)

    # 3. Real-time Push (Pusher)
    # pusher_client.trigger(
    #     f"private-user-{user_id}", 
    #     "new-notification", 
    #     {
    #         "id": str(notification.id),
    #         "title": title,
    #         "message": message,
    #         "unread_count": int(redis.hget(redis_key, "unread_count"))
    #     }
    # )

from sqlmodel import func, select
from math import ceil
from fastapi import HTTPException, status

def paginate(
    *,
    request: Request,
    session: Session,
    stmt: Any,
    page: int = 1,
    page_size: int = 10,
    endpoint_name: str,
    path_params: dict = None
) -> dict:
    """Generic pagination helper for SQLModel/SQLAlchemy"""
    # 1. Sanitize inputs
    page = max(page, 1)
    page_size = min(max(page_size or 10, 1), 100)
    offset = (page - 1) * page_size

    # 2. Get total count
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total_count = session.exec(count_stmt).one()

    # 3. Calculate pages
    total_pages = max(ceil(total_count / page_size), 1) if total_count else 0
    
    if page > total_pages and total_count > 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Page {page} is out of range."
        )

    # 4. Execute paginated query
    results = session.exec(stmt.offset(offset).limit(page_size)).all()

    # 5. Build URL helpers (Assuming you have get_prev_next_page_num and build_url)
    # If not, you can manually build strings from request.url
    prev_num = page - 1 if page > 1 else None
    next_num = page + 1 if page < total_pages else None

    # Replace these with your actual URL builders
    prev_page = str(request.url.include_query_params(page=prev_num)) if prev_num else None
    next_page = str(request.url.include_query_params(page=next_num)) if next_num else None

    return {
        "data": results,
        "count": total_count,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "prev_page": prev_page,
        "next_page": next_page
    }