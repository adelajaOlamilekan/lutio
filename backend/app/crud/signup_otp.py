from sqlalchemy.orm import Session
from app.models.auth import SignupOtp
from datetime import datetime, timezone


import uuid


def create_otp(
    *,
    session: Session,
    user_id: uuid.UUID,
    challenge: dict,
) -> SignupOtp:
    """
    Persist a signup OTP challenge, explicitly bound to a user.
    """
    otp = SignupOtp(
        user_id=user_id,
        **challenge,
    )

    session.add(otp)
    session.commit()
    session.refresh(otp)
    return otp

def get_active_signup_otp(session: Session, email: str) -> SignupOtp | None:
    now = datetime.now(timezone.utc)
    return (
        session.query(SignupOtp)
        .filter(
            SignupOtp.email == email,
            SignupOtp.verified.is_(False),
            SignupOtp.expires_at > now,
            SignupOtp.attempts_left > 0,
        )
        .order_by(SignupOtp.created_at.desc())
        .limit(1)
    ).first()

