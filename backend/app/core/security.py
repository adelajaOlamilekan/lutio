from __future__ import annotations
from typing import Any

import jwt
from passlib.context import CryptContext

import secrets
import hmac
import hashlib
import pyotp
from datetime import datetime, timedelta, timezone
from uuid import uuid4
# from sqlalchemy.orm import Session

from app.crud.signup_otp import get_active_signup_otp

from app.core.config import settings
from cryptography.fernet import Fernet
from typing import Optional
from urllib.parse import urlparse
import qrcode
from qrcode.constants import ERROR_CORRECT_M
from sqlmodel import delete, Session, select

from app.core.constants import ALPHABET

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


ALGORITHM = "HS256"


def create_access_token(subject: str | Any, expires_delta: timedelta) -> str:
    expire = datetime.now(timezone.utc) + expires_delta
    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

OTP_LENGTH = 6
OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5

# @dataclass(frozen=True)
# class TotpConfig:
#     issuer: str = settings.PROJECT_NAME
#     digits: int = 6
#     interval: int = 180
#     valid_window: int = 1


# class TotpService:
#     """Generates and Verifies OTP"""

#     def __init__(self, config: TotpConfig):
#         self.cfg = config

#     def generate_secret(self) -> str:
#         return pyotp.random_base32()

#     def provisioning_uri(self, *, secret: str, email: str) -> str:
#         """URI used to create a QR code."""
#         totp = pyotp.TOTP(secret, digits=self.cfg.digits, interval=self.cfg.interval)
#         return totp.provisioning_uri(name=email, issuer_name=self.cfg.issuer)

#     def _totp(self, secret: str) -> pyotp.TOTP:
#         return pyotp.TOTP(secret, digits=self.cfg.digits, interval=self.cfg.interval)

#     def verify(
#         self,
#         *,
#         secret: str,
#         code: str,
#         last_used_step: Optional[int] = None,
#         at_time: Optional[datetime] = None,
#     ) -> tuple[bool, Optional[int]]:
#         """
#         Returns (ok, new_step).
#         new_step is the timestep used for replay protection.
#         """
#         # Normalize code input
#         code = code.strip().replace(" ", "")
#         if not code.isdigit() or len(code) != self.cfg.digits:
#             return False, None

#         now = at_time or datetime.now(timezone.utc)
#         totp = self._totp(secret)

#         ok = totp.verify(code, valid_window=self.cfg.valid_window, for_time=now.timestamp())
#         if not ok:
#             return False, None

#         # Replay protection: reject if same time-step already used
#         current_step = totp.timecode(now.timestamp())
#         if last_used_step is not None and current_step <= last_used_step:
#             return False, None

#         return True, current_step

def generate_numeric_otp(length: int = OTP_LENGTH) -> str:
    max_value = 10 ** length
    return f"{secrets.randbelow(max_value):0{length}d}"

def hash_otp(*, otp: str, challenge_id: str, pepper: str) -> str:
    """
    HMAC-based OTP hash (fast, safe for short-lived secrets)
    """
    msg = f"{challenge_id}:{otp}".encode()
    return hmac.new(pepper.encode(), msg, hashlib.sha256).hexdigest()

def create_otp_challenge(*, email: str, pepper: str) -> dict:
    """
    Returns OTP + DB-ready challenge payload
    """
    otp = generate_numeric_otp()
    challenge_id = str(uuid4())

    otp_hash = hash_otp(
        otp=otp,
        challenge_id=challenge_id,
        pepper=pepper,
    )

    now = datetime.now(timezone.utc)

    return {
        "otp": otp,  # ONLY for email sending
        "challenge": {
            "id": challenge_id,
            "email": email,
            "otp_hash": otp_hash,
            "expires_at": now + timedelta(minutes=settings.OTP_TTL_MINUTES),
            "attempts_left": settings.OTP_MAX_ATTEMPTS,
            "verified": False,
            "created_at": now,
        },
    }

def verify_signup_otp(
    *,
    session: Session,
    email: str,
    code: str,
) -> bool:
    otp_row = get_active_signup_otp(session=session, email=email)
    if not otp_row:
        return False

    expected = otp_row.otp_hash
    provided = hash_otp(otp=code, challenge_id=otp_row.id, pepper=settings.OTP_PEPPER)

    if hmac.compare_digest(expected, provided):
        otp_row.verified = True
        session.add(otp_row)
        session.commit()
        return True

    # wrong code
    otp_row.attempts_left -= 1
    session.add(otp_row)
    session.commit()
    return False

def _fernet() -> Fernet:
    return Fernet(settings.TOTP_ENC_KEY)

def encrypt_secret(secret: str) -> bytes:
    return _fernet().encrypt(secret.encode("utf-8"))

def decrypt_secret(token: bytes) -> str:
    return _fernet().decrypt(token).decode("utf-8")

def new_totp_secret() -> str:
    return pyotp.random_base32()

def provision_uri(*, secret: str, email: str, issuer: str)-> str:
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)

def verify_totp_code(*, secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)

def generate_qr_code(*, provisioned_uri:str)-> bytes:
    print(provisioned_uri)
    if not provisioned_uri or not provisioned_uri.strip():
        raise ValueError("Invalid URI code")
    parsed_uri = urlparse(provisioned_uri)
    if parsed_uri.scheme.lower() != "otpauth":
        raise ValueError("Invalid URI code")
    
    png_bytes: Optional[bytes] = None

    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        qr.add_data(provisioned_uri)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")

        import io

        buf = io.BytesIO()

        img.save(buf, format="PNG")
        png_bytes = buf.getvalue()
    except ModuleNotFoundError:
        raise ValueError("Error generating QRCode")

    if png_bytes is None:
        import segno
        import io

        try:
            qr = segno.make(provisioned_uri, error="m")
            buf = io.BytesIO()
            qr.save(buf, kind="png", scale=10, border=2)
            png_bytes = buf.getvalue()
        except ModuleNotFoundError:
            raise ValueError("Error generating QRCode")
    
    if png_bytes is None:
        raise RuntimeError(
            "No supported QR library found"
        )

    return png_bytes

def format_backup_code(code: str)-> str:
    return f"{code[0:4]}-{code[4:8]}-{code[8:12]}"

def generate_backup_codes(count: int =settings.BACKUP_CODE_COUNT) -> list[str]:
    codes: list[str] = []

    for _ in range(count):
        code = "".join(secrets.choice(ALPHABET) for _ in range(12))
        codes.append(format_backup_code(code))
    return codes

def normalize_backup_code(code: str) -> str:
    return code.replace("-", "").strip().upper()

def hash_backup_code(code: str) -> str:
    normalized_code = normalize_backup_code(code)
    return pwd_context.hash(normalized_code)

def verify_backup_code(code: str, code_hash:str)->bool:
    normalized_code = normalize_backup_code(code)
    return pwd_context.verify(normalized_code, code_hash)

import uuid
from app.models.auth import BackupCode
def rotate_backup_codes(*, session: Session, user_id: uuid.UUID, count: int=settings.BACKUP_CODE_COUNT):
    # Deleted old codes and create a fresh set. Returns plaintext codes ONCE

    session.exec(delete(BackupCode).where(BackupCode.user_id == user_id))

    plaintext = generate_backup_codes(count)
    session.add_all([BackupCode(user_id=user_id, code_hash=hash_backup_code(code)) for code in plaintext])
    session.commit()
    return plaintext

def consume_backup_code(session: Session, *, user_id: uuid.UUID, submitted_code: str) -> bool:
    """
    Single-use: marks a matching unused code as used.
    """
    rows = session.exec(
        select(BackupCode).where(BackupCode.user_id == user_id, BackupCode.used_at.is_(None))
    ).all()

    for row in rows:
        if verify_backup_code(submitted_code, row.code_hash):
            row.used_at = datetime.now(timezone.utc)
            session.add(row)
            session.commit()
            return True

    return False