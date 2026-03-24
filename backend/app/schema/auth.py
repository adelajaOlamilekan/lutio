from pydantic import EmailStr
from sqlmodel import SQLModel, Field
from fastapi import Depends
from fastapi.security import OAuth2PasswordRequestForm
from typing import Optional, Annotated
from fastapi import Depends, Form
from fastapi.security import OAuth2PasswordRequestForm
from app.models.user import User
from app.schema.user import UserResponse
from app.schema.message import Message

class VerifySignupOtpIn(SQLModel):
    email: EmailStr
    code: str

class TwoFAConfrm(SQLModel):
    code: str

class TwoFASetupOut(SQLModel):
    qr_uri: str
    uri: str

class TwoFAVerifyOut(SQLModel):
    backup_codes: list[str]
    message: str

class PasswordRecovery(SQLModel):
    email: EmailStr

class GenerateOTP(SQLModel):
    email: EmailStr

class OAuth2PasswordEmailRequestForm:
    """
    Accepts both:
      - email (preferred, shown in Swagger)
      - username (OAuth2 spec field, used by many clients)
    """

    def __init__(
        self,
        username: Optional[str] = Form(default=None, description="This should be the email of the user"),
        email: Optional[str] = Form(default=None),
        # username: Optional[str] = Form(default=None),
        password: str = Form(...),
        scope: str = Form(default=""),
        client_id: Optional[str] = Form(default=None),
        client_secret: Optional[str] = Form(default=None),
        grant_type: Optional[str] = Form(default=None),
    ):
        # Prefer `email`, fallback to `username`
        identity = email or username
        if not identity:
            # FastAPI will return 422 if missing; raising makes it explicit
            raise ValueError("email is required")

        self.email = identity
        self.password = password
        self.scopes = scope.split()
        self.client_id = client_id
        self.client_secret = client_secret
        self.grant_type = grant_type

# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
    # user: UserResponse


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)

# class UpdatePassword(SQLModel):
#     current_password: str = Field(min_length=8, max_length=128)
#     new_password: str = Field(min_length=8, max_length=128)
