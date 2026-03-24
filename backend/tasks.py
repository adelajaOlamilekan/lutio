from celery_app import celery_app
from celery.utils.log import get_task_logger
import boto3
from botocore.exceptions import NoCredentialsError
from app.models.document import Document, DocumentTransmittal, DocumentVersion, DocumentPermission
from sqlmodel import Session, create_engine, select
from app.core.config import settings
import os
from app.core.enums.document import DocumentType, DocumentPermission, DocumentExtension
from app.core.enums.common import UploadStatus
from app.crud import document as doc_crud
from fastapi import HTTPException, status
from app.utils import upload_to_s3, get_object_from_s3, download_from_s3
from app.utils import generate_pdf_thumbnail, generate_docx_thumbnail, render_email_template, send_email
from io import BytesIO
from app.core.constants import DOCUMENT_LINK_EXPIRY_TIME
from datetime import datetime, timezone
import uuid

logger = get_task_logger(__name__)

engine = create_engine(str(settings.SQLALCHEMY_DATABASE_URI))

@celery_app.task(bind=True)
def upload_document_task(
    self,
    document_id: str,
    s3_bucket: str,
    s3_key: str,
    thumbnail_s3_key: str,
):
    """
    Heavy background processing:
    - Pulls file from S3
    - Generates + uploads thumbnail
    - Updates Document status + thumbnail_url
    """
    doc_uuid = uuid.UUID(document_id)
    session = Session(engine)
    doc = None

    try:
        # 1. Fetch record from DB
        doc = session.get(Document, doc_uuid)
        if not doc or doc.is_deleted:
            logger.error(f"Document {document_id} not found or deleted.")
            return {"status": "error", "message": "Document not found"}

        # 2. Download the file content from S3 (Source of Truth)
        # Replacing the passed 'file_content' with a fetch
        file_content = download_from_s3(bucket=s3_bucket, key=s3_key)
        if not file_content:
            raise Exception("Failed to download file content from S3")

        # 3. Generate thumbnail based on extension
        thumb_bytes = None
        ext = (doc.file_extension or "").lower()

        if ext == "pdf":
            thumb_bytes = generate_pdf_thumbnail(file_content)
        elif ext in ("doc", "docx"):
            thumb_bytes = generate_docx_thumbnail(file_content)

        # 4. If thumbnail generated, upload it and get link
        if thumb_bytes:
            upload_to_s3(
                bucket=s3_bucket, 
                key=thumbnail_s3_key, 
                data=thumb_bytes, 
                content_type="image/png"
            )
            # Generate a presigned URL for the UI to display
            presigned_url = get_object_from_s3(
                s3_bucket, 
                thumbnail_s3_key, 
                expiration_time=DOCUMENT_LINK_EXPIRY_TIME
            )
            doc.thumbnail_url = presigned_url
            doc.thumbnail_s3_key = thumbnail_s3_key

        # 5. Mark as completed
        doc.status = UploadStatus.COMPLETED
        session.add(doc)
        session.commit()

        logger.info(f"Successfully processed Document={doc.id}")
        return {"status": "ok"}

    except Exception as e:
        session.rollback()
        logger.exception(f"Processing failed for document_id={document_id}: {e}")

        # Update DB to FAILED status
        try:
            if doc:
                doc.status = UploadStatus.FAILED
                session.add(doc)
                session.commit()
        except Exception:
            session.rollback()

        # Retry the task (max_retries default is usually 3)
        raise self.retry(exc=e, countdown=10)

    finally:
        session.close()

@celery_app.task(bind=True)
def transmit_documents_task(
    self, file_content, s3_key, bucket_name, doc_id, content_type,
    sender_organization_id, receiver_organization_id, project_id,
    transmitted_by_user_id, receiving_controller_id, permision, file_extension):
    """This task uploads the document to S3 and updates the document's status."""
    session = Session(engine)  
    try:
        # Upload the document to S3
        # s3_client = boto3.client("s3")
        # s3_client.put_object(
        #     Bucket=bucket_name, Key=s3_key, Body=file_content, ContentType=content_type
        # )

        # Step 2: Update the document's status in the database
        document = doc_crud.get_document_by_id(
            session=session, document_id=doc_id, 
            project_id=project_id
        )
        if not document:
            raise HTTPException(satus_code= status.HTTP_404_NOT_FOUND, detail=f"Document not found.")

        # Upload the document to S3
        upload_to_s3(bucket=bucket_name, key=s3_key, data=file_content, content_type=content_type)

        # Step 2: Generate the thumbnail based on the document type (PDF, DOC, DOCX)
        thumbnail_data = None
        #project/company/department
        thumbnail_s3_key = f"projects/{project_id}/documents/{doc_id}/thumbnail.png"
        
        if file_extension == "pdf":
            # For PDF documents, generate a thumbnail from the first page
            thumbnail_data = generate_pdf_thumbnail(file_content)
        elif file_extension in ["doc", "docx"]:
            # For DOC/DOCX, generate a thumbnail after converting to PDF
            thumbnail_data = generate_docx_thumbnail(file_content)
        
        print("Thumbnail data", thumbnail_data)

        if thumbnail_data:
            # Step 3: Upload the thumbnail to S3
            upload_to_s3(bucket=bucket_name, key=thumbnail_s3_key, data=thumbnail_data, content_type="image/png")
            presigned_url = get_object_from_s3(bucket_name, thumbnail_s3_key, expiration_time=DOCUMENT_LINK_EXPIRY_TIME)
            document.thumbnail_url = presigned_url
            document.thumbnail_s3_key = thumbnail_s3_key
            logger.info(f"Thumbnail uploaded to S3 with key {thumbnail_s3_key}.")

        next_version = doc_crud.get_next_document_version_number(session=session, document_id=doc_id)
        doc_version = DocumentVersion(
            document_id=doc_id,
            version=next_version,
            file_name=document.file_name,
            content_type=document.content_type,
            s3_bucket=document.s3_bucket,
            s3_key=document.s3_key,
            uploaded_by_user_id=document.user_id,
        )

        session.add(doc_version)

        # Create the DocumentTransmittal entry
        transmittal = DocumentTransmittal(
            document_id=doc_version.id,
            sender_organization_id=sender_organization_id,
            receiver_organization_id=receiver_organization_id,
            receiving_controller_id=receiving_controller_id,
            transmitted_by_user_id=transmitted_by_user_id,
            status=UploadStatus.IN_PROGRESS, 
            permission= permision
        )
        session.add(transmittal)

        doc_permission = DocumentPermission(
             document_id=doc_id,
             receiver_organization_id=receiver_organization_id,
             receiver_id=receiving_controller_id,
             sender_organization_id=sender_organization_id,
             sender_id=transmitted_by_user_id,
             permission=permision      
        )

        session.add(doc_permission)
        
        session.commit()
        logger.info(f"Transmittal record created for document {doc_id}.")


        document.status = UploadStatus.COMPLETED
        transmittal.status = UploadStatus.COMPLETED
        session.commit()
        logger.info(f"Document {doc_id} status updated to COMPLETED")
        logger.info(f"Transmital {transmittal.id} status updated to COMPLETED")

    except NoCredentialsError as e:
        logger.error(f"Error uploading document {doc_id} to S3: No credentials found. {str(e)}")
        raise self.retry(exc=e)
    except Exception as e:
            session.rollback() 

            logger.error(f"Error uploading document {doc_id} to S3: {e}")

            # Only try to update status if objects exist (and in a new transaction)
            try:
                if document:
                    document.status = UploadStatus.FAILED
                    session.add(document)
                if transmittal:
                    transmittal.status = UploadStatus.FAILED
                    session.add(transmittal)
                session.commit()
            except Exception:
                session.rollback()

            raise self.retry(exc=e)

    finally:
            session.close()


@celery_app.task(bind=True)
def send_handover_email_task(
    self,
    receiver_email: str,
    receiver_name: str,
    sender_name: str,
    document_name: str,
    project_name: str,
    action_url: str
):
    """Asynchronously sends a notification email to the document receiver."""
    subject = f"Document Submission: {document_name}"
    
    template_data = {
        "receiver_name": receiver_name,
        "sender_name": sender_name,
        "document_name": document_name,
        "project_name": project_name,
        "action_url": action_url
    }

    html_content = render_email_template(template_name="document_submission.html", context=template_data)
    send_email(email_to=receiver_email, subject=subject, html_content=html_content)


@celery_app.task(bind=True)
def send_email_notification_task(
    self,
    recipient_email: str,
    subject: str,
    template_name: str,
    context: dict
):
    """
    Generic task to send emails. 
    template_name: e.g., 'document_transmission.html' or 'invitation.html'
    """
    try:
        # 1. Render template with Jinja2
        html_content = render_email_template(template_name=template_name, context=context)
        
        # 2. Send via your preferred mailer (SendGrid, Postmark, SMTP)
        send_email(
            email_to=recipient_email,
            subject=subject,
            html_content=html_content
        )
        return {"Message": f"Email sent to {recipient_email} successfully"}
    except Exception as e:
        logger.error(f"Failed to send email to {recipient_email}: {e}")
        raise self.retry(exc=e, countdown=60)

@celery_app.task(bind=True)
def send_bulk_admin_review_notification_task(
    self,
    project_id: str,
    sender_org_id: str,
    receiver_org_id: str,
    context: dict
):
    """
    Background task that finds all relevant admins and 
    sends individual emails to them.
    """

    admin_emails = None

    with Session(engine) as session:
        # 1. Fetch admin emails inside the worker
        admin_emails = doc_crud.get_project_admins_for_handover(
            session, 
            project_id=uuid.UUID(project_id)
            # receiver_org_id=uuid.UUID(receiver_org_id)
        )

    # 2. Loop through and send
    subject = f"Document Reviewed: {context['new_revision']}"
    
    for email in admin_emails:
        try:
            html_content = render_email_template(template_name="admin_review_notification.html", context=context)
            send_email(email_to=email, subject=subject, html_content=html_content)
        except Exception as e:
            logger.error(f"Failed to send review email to {email}: {e}")
            # We don't want one bad email to kill the whole loop, 
            # but we log it for debugging.
    
    return {"email": admin_emails}