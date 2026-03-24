from sqlmodel import Session, delete
from app.models.user import User
import uuid
from fastapi import HTTPException

from app.models.auth import BackupCode
def set_twofa_temp_secret(*, session: Session, user: User, temp_secret: bytes)-> User:
    user.totp_temp_secret = temp_secret
    session.add(user)
    session.commit()
    session.refresh(user)
    return user

def enable_twofa(*, session: Session, user: User, secret: bytes)-> User:
    user.totp_secret = secret
    user.totp_temp_secret = None
    user.totp_enabled = True
    session.add(user)
    session.commit()
    session.refresh(user)
    return user

def delete_backup_codes(*, session: Session, user:User):
    try:
        session.exec(delete(BackupCode).where(BackupCode.user_id == user.id))
        session.add(user)
        session.commit()
    except Exception:
        raise HTTPException(status_code=400, detail="Error on the server")
    return True 