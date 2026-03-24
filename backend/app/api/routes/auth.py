from datetime import timedelta, datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, Response, status
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel

from app.crud import user as user_crud
from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
from app.core import security
from app.core.config import settings
from app.core.security import get_password_hash, verify_signup_otp
from app.models.user import User
from app.schema.auth import (
    NewPassword, Token, PasswordRecovery, 
    TwoFAConfrm, TwoFASetupOut, VerifySignupOtpIn,
    GenerateOTP, TwoFAVerifyOut
)

from app.schema.user import UserCreate, UserPublic, UserResponse
from app.schema.message import Message
import pyotp
import uuid

from app.utils import (
    generate_password_reset_token,
    generate_reset_password_email,
    send_email,verify_password_reset_token, 
    upload_to_s3, get_object_from_s3,
    generate_token
)

from app.core.security import (
    create_otp_challenge, new_totp_secret, 
    provision_uri, verify_totp_code,
    encrypt_secret, decrypt_secret,
    generate_qr_code, rotate_backup_codes
)
from app.crud.signup_otp import create_otp
from app.crud.twofa import set_twofa_temp_secret, enable_twofa, delete_backup_codes
from app.utils import generate_signup_otp_email
from app.core.config import settings
from app.schema.auth import OAuth2PasswordEmailRequestForm
import secrets

router = APIRouter(tags=["Authentication"])


@router.post("/login/access-token")
def login(
    session: SessionDep, form_data: OAuth2PasswordEmailRequestForm = Depends()
) -> Any:
    """
    OAuth2 compatible token login, get an access token for future requests
    """
    print(form_data.email.lower())
    user = user_crud.authenticate(
        session=session, email=form_data.email.lower(), password=form_data.password
    )
    if not user:
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    elif not user.is_verified:
        raise HTTPException(status_code=400, detail="User not verified")
    
    if user.totp_enabled:
        # We don't give the access token yet. 
        # We tell the frontend to show the 2FA input field.
        return {
            "requires_2fa": True,
            "user_id": str(user.id),
            "message": "Two-factor authentication required"
        }
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    # user_result = user.model_
    return Token(
        access_token=security.create_access_token(
            user.id, expires_delta=access_token_expires
        )
    )

@router.post("/login/verify-2fa")
def login_2fa(
    session: SessionDep,
    user_id: str,
    otp_code: str
) -> Token:
    user_id = uuid.UUID(user_id)
    user = session.get(User, user_id)
    if not user or not user.totp_secret:
        raise HTTPException(status_code=404, detail="User not found or 2FA not set up")

    totp_secret = decrypt_secret(user.totp_secret)
    if not verify_totp_code(secret=totp_secret, code=otp_code):
        # Optional: To implement check for backup codes here if the OTP fails
        raise HTTPException(status_code=400, detail="Invalid 2FA code")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return Token(
        access_token=security.create_access_token(
            user.id, expires_delta=access_token_expires
        )
    )

@router.post("/me/2fa/disable")
def disable_2fa(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    otp_code: str
) -> Any:
    
    if not current_user.totp_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="2FA is not enabled"
        )

    totp_secret = decrypt_secret(current_user.totp_secret)
    if not verify_totp_code(secret=totp_secret, code=otp_code):
        # Optional: Will implement back up code logic here
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Invalid 2FA code"
        )

    current_user.totp_enabled = False
    current_user.totp_secret = None
    current_user.totp_temp_secret = None

    backup_deleted = delete_backup_codes(session=session, user=current_user)

    if not backup_deleted:
        raise HTTPException(status_code=400, detail="Error occured on the server")
    
    return {"message": "Two-factor authentication has been disabled successfully."}

@router.post("/verify-signup-otp")
def verify_otp(*, session: SessionDep, payload: VerifySignupOtpIn) -> Message:

    token_verified = verify_signup_otp(
        session=session,
        email=payload.email,
        code=payload.code
    )
    if not token_verified:
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    user_is_verified = user_crud.verify_user(session=session, email=payload.email)
    
    if not user_is_verified:
        raise HTTPException(status_code=400, detail="User not verified")

    return Message(message="User is verified")

@router.post("/generate-otp")
def generate_otp(*, session: SessionDep, user_in: GenerateOTP, background_tasks: BackgroundTasks) -> Message:

    user = user_crud.get_user_by_email(session=session, email=user_in.email)
    if not user:
        return HTTPException(status_code=400, detail="This user doesn't exist in the system")
    
    result = create_otp_challenge(
        email=user_in.email,
        pepper=settings.OTP_PEPPER,
    )

    create_otp(session=session, user_id=user.id, challenge=result["challenge"])

    email_data = generate_signup_otp_email(
        email_to=user.email, 
        fullname=user.full_name, 
        otp=result["otp"]
    )
        # email_data = generate_new_account_email(
        #     email_to=user_in.email, username=user_in.email, password=user_in.password
        # )
        # print(user_in.email, email_data.subject, email_data.html_content)
    background_tasks.add_task(
        send_email,
        email_to=user.email,
        subject=email_data.subject,
        html_content=email_data.html_content,
    )
    return Message(message="OTP sent to mail")

# @router.post("/login/test-token", response_model=UserPublic)
# def test_token(current_user: CurrentUser) -> Any:
#     """
#     Test access token
#     """
#     return current_user


@router.post("/password-recovery")
def recover_password(password_recovery: PasswordRecovery, session: SessionDep, background_task:BackgroundTasks) -> Message:
    """
    Password Recovery
    """
    user = user_crud.get_user_by_email(session=session, email=password_recovery.email)

    if not user:
        raise HTTPException(
            status_code=404,
            detail="The user with this email does not exist in the system.",
        )
    password_reset_token = generate_password_reset_token(email=password_recovery.email)
    email_data = generate_reset_password_email(
        email_to=user.email, username=user.full_name, token=password_reset_token
    )

    background_task.add_task(
        send_email,
        email_to=user.email,
        subject=email_data.subject,
        html_content=email_data.html_content
    )
    return Message(message="Password recovery email sent")


@router.post("/reset-password")
def reset_password(session: SessionDep, body: NewPassword) -> Message:
    """
    Reset password
    """
    email = verify_password_reset_token(token=body.token)
    if not email:
        raise HTTPException(status_code=400, detail="Invalid token")
    user = user_crud.get_user_by_email(session=session, email=email)
    if not user:
        raise HTTPException(
            status_code=404,
            detail="The user with this email does not exist in the system.",
        )
    elif not user.is_verified:
        raise HTTPException(status_code=400, detail="Unverified user")
    hashed_password = get_password_hash(password=body.new_password)
    user.hashed_password = hashed_password
    session.add(user)
    session.commit()
    return Message(message="Password updated successfully")


# @router.post(
#     "/password-recovery-html-content/{email}",
#     dependencies=[Depends(get_current_active_superuser)],
#     response_class=HTMLResponse,
# )
# def recover_password_html_content(email: str, session: SessionDep) -> Any:
#     """
#     HTML Content for Password Recovery
#     """
#     user = crud.get_user_by_email(session=session, email=email)

#     if not user:
#         raise HTTPException(
#             status_code=404,
#             detail="The user with this username does not exist in the system.",
#         )
#     password_reset_token = generate_password_reset_token(email=email)
#     email_data = generate_reset_password_email(
#         email_to=user.email, email=email, token=password_reset_token
#     )

#     return HTMLResponse(
#         content=email_data.html_content, headers={"subject:": email_data.subject}
#     )

@router.post("/2fa/setup", response_model=TwoFASetupOut)
async def setup_2fa(*, session: SessionDep, current_user: CurrentUser) ->TwoFASetupOut:
    if current_user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA already enabled")
    
    secret = new_totp_secret()
    temp_secret = encrypt_secret(secret)

    set_twofa_temp_secret(session=session, user=current_user, temp_secret=temp_secret)

    uri = provision_uri(
        secret=secret,
        email=str(current_user.email),
        issuer=settings.PROJECT_NAME
    )

    try:
        png = generate_qr_code(provisioned_uri=uri)
        token = generate_token()
        filename= f"2fa/qrcode/{token}.png".strip().lower().replace(" ", "-")
        upload_to_s3(bucket=settings.ASSETS_BUCKET, key=filename, data=png, content_type="image/png")
        qr_uri = get_object_from_s3(bucket=settings.ASSETS_BUCKET, key=filename)
    except Exception as e :
        raise HTTPException(status_code=400, detail="Failed to setup 2FA. Try again")
    return TwoFASetupOut(qr_uri=qr_uri, uri=uri)

@router.post("/2fa/confirm")
def confirm_2fa(*, session: SessionDep, current_user: CurrentUser, payload: TwoFAConfrm)->TwoFAVerifyOut:
    if current_user.totp_enabled:
        raise HTTPException(status_code=400, detail="2FA already enabled")
    
    if not current_user.totp_temp_secret:
        raise HTTPException(status_code=400, detail="No 2FA setup")
    
    code = payload.code.strip().replace(" ", "")

    secret = decrypt_secret(current_user.totp_temp_secret)

    if not verify_totp_code(secret=secret, code=code):
        raise HTTPException(status_code=400, detail="Invalid code")
    
    try:
        backup_codes = rotate_backup_codes(session=session, user_id=current_user.id, count=settings.BACKUP_CODE_COUNT)

        print(f"backup codes: {backup_codes}")
        enable_twofa(session=session, user=current_user, secret=encrypt_secret(secret))
    except Exception as e:
        return HTTPException(status_code=400, detail="A error on our server")

    return TwoFAVerifyOut(message="Two Factor enabled", backup_codes=backup_codes)