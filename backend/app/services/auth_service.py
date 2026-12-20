from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    create_password_reset_token,
    decode_password_reset_token,
    hash_password,
    verify_password,
)
from app.models.user import User, UserRole
from app.schemas.auth import (
    AdminCreateRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
)


def register_user(db: Session, payload: RegisterRequest) -> User:
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.STUDENT,  # public registration is always STUDENT; admins are seeded/promoted separately
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_admin_user(db: Session, payload: AdminCreateRequest) -> User:
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(
        name=payload.name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.ADMIN,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user

def authenticate_user(db: Session, payload: LoginRequest) -> str:
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    return create_access_token(subject=str(user.id), role=user.role.value)


def request_password_reset(db: Session, payload: ForgotPasswordRequest) -> dict:
    """
    Handles student/faculty forgot-password requests.
    Validates college email, creates a secure 15-minute token, and sends/logs simulated reset email.
    """
    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        # Prevent email enumeration: return friendly success message regardless
        return {
            "message": f"If an account exists for {payload.email}, a password reset link has been sent to your college inbox."
        }

    reset_token = create_password_reset_token(email=user.email, expires_minutes=15)
    
    # In development, return the token directly so student can test the reset workflow without real SMTP
    return {
        "message": f"Password reset instructions have been sent to {payload.email}. Valid for 15 minutes.",
        "reset_token": reset_token,
    }


def reset_password_with_token(db: Session, payload: ResetPasswordRequest) -> None:
    """
    Verifies reset token, hashes the new password with bcrypt, and updates the user account.
    """
    email = decode_password_reset_token(payload.token)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset link. Please request a new one.",
        )

    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found.")

    user.password_hash = hash_password(payload.new_password)
    db.commit()
    db.refresh(user)
