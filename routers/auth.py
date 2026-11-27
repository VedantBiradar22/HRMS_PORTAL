import os
import random
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Any, Dict

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from schemas.employee import ForgotPasswordRequest, LoginRequest, ResetPasswordOtpRequest
from utils.hashing import hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
security = HTTPBearer(auto_error=False)

SECRET_KEY = os.getenv("JWT_SECRET", "change-this-secret-in-env")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 12
OTP_EXPIRE_MINUTES = 10


def create_access_token(payload: Dict[str, Any]) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    to_encode = {**payload, "exp": expire}
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def ensure_otp_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                id INT AUTO_INCREMENT PRIMARY KEY,
                email VARCHAR(100) NOT NULL,
                otp_code VARCHAR(10) NOT NULL,
                expires_at DATETIME NOT NULL,
                used TINYINT(1) DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_email_otp (email, otp_code)
            )
            """
        )
    )
    db.commit()


def ensure_credentials_log_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS employee_credentials_log (
                employee_id INT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) NOT NULL,
                department VARCHAR(100) NOT NULL,
                role VARCHAR(50) NOT NULL,
                access_password VARCHAR(100) NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()


def send_otp_email_if_configured(recipient_email: str, otp_code: str) -> None:
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASS", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "noreply@hrms.local").strip()

    if not smtp_host or not smtp_user or not smtp_pass:
        return

    msg = EmailMessage()
    msg["Subject"] = "HRMS Password Reset OTP"
    msg["From"] = smtp_from
    msg["To"] = recipient_email
    msg.set_content(
        f"Your HRMS password reset OTP is: {otp_code}\n"
        f"This OTP expires in {OTP_EXPIRE_MINUTES} minutes."
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
        )

    token = credentials.credentials
    try:
        decoded = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
        )

    user_id = decoded.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
        )

    row = db.execute(
        text(
            """
            SELECT id, name, email, department, role, salary
            FROM employees
            WHERE id = :emp_id
            """
        ),
        {"emp_id": int(user_id)},
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )

    normalized_role = str(row["role"] or "employee").strip().lower()
    if normalized_role not in ("admin", "employee"):
        normalized_role = "employee"

    return {
        "id": row["id"],
        "employee_id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "department": row["department"],
        "role": normalized_role,
        "salary": int(row["salary"] or 0),
    }


def require_admin(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if str(current_user.get("role", "")).lower() != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required for this action.",
        )
    return current_user


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    row = db.execute(
        text(
            """
            SELECT id, name, email, department, role, password, salary
            FROM employees
            WHERE LOWER(email) = LOWER(:email)
            LIMIT 1
            """
        ),
        {"email": payload.email.strip()},
    ).mappings().first()

    if not row or not verify_password(payload.password, row["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    normalized_role = str(row["role"] or "employee").strip().lower()
    if normalized_role not in ("admin", "employee"):
        normalized_role = "employee"

    token = create_access_token({"sub": str(row["id"]), "role": normalized_role})

    user_obj = {
        "id": row["id"],
        "employee_id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "department": row["department"],
        "role": normalized_role,
        "salary": int(row["salary"] or 0),
    }

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": normalized_role,
        "employee_id": row["id"],
        "user": user_obj,
    }


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    ensure_otp_table(db)
    email = payload.email.strip().lower()

    emp = db.execute(
        text("SELECT id, email FROM employees WHERE LOWER(email) = :email LIMIT 1"),
        {"email": email},
    ).mappings().first()

    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No employee account found with this email.",
        )

    otp_code = f"{random.randint(100000, 999999)}"
    expires_at = datetime.utcnow() + timedelta(minutes=OTP_EXPIRE_MINUTES)

    db.execute(
        text("UPDATE password_reset_otps SET used = 1 WHERE LOWER(email) = :email AND used = 0"),
        {"email": email},
    )
    db.execute(
        text(
            """
            INSERT INTO password_reset_otps (email, otp_code, expires_at, used)
            VALUES (:email, :otp_code, :expires_at, 0)
            """
        ),
        {"email": email, "otp_code": otp_code, "expires_at": expires_at},
    )
    db.commit()

    email_status = "SMTP not configured"
    if os.getenv("SMTP_HOST") and os.getenv("SMTP_USER") and os.getenv("SMTP_PASS"):
        try:
            send_otp_email_if_configured(email, otp_code)
            email_status = "Email sent via Gmail SMTP"
        except Exception as smtp_err:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Gmail SMTP delivery failed: {smtp_err}",
            )

    return {
        "message": f"OTP sent to {email} ({email_status}). Valid for {OTP_EXPIRE_MINUTES} minutes.",
        "expires_in_minutes": OTP_EXPIRE_MINUTES,
    }


@router.post("/reset-password-otp")
def reset_password_otp(payload: ResetPasswordOtpRequest, db: Session = Depends(get_db)):
    ensure_otp_table(db)
    ensure_credentials_log_table(db)

    email = payload.email.strip().lower()
    otp_code = payload.otp.strip()

    record = db.execute(
        text(
            """
            SELECT id, expires_at, used
            FROM password_reset_otps
            WHERE LOWER(email) = :email AND otp_code = :otp_code
            ORDER BY id DESC
            LIMIT 1
            """
        ),
        {"email": email, "otp_code": otp_code},
    ).mappings().first()

    if not record or int(record["used"] or 0) == 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used OTP.",
        )

    expires_at = record["expires_at"]
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)

    if datetime.utcnow() > expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="OTP has expired. Request a new OTP.",
        )

    emp_row = db.execute(
        text("SELECT id, name, email, department, role FROM employees WHERE LOWER(email) = :email LIMIT 1"),
        {"email": email},
    ).mappings().first()
    if not emp_row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee account not found.",
        )

    hashed_pw = hash_password(payload.new_password)
    db.execute(
        text("UPDATE employees SET password = :password WHERE id = :emp_id"),
        {"password": hashed_pw, "emp_id": emp_row["id"]},
    )

    updated_log = db.execute(
        text(
            """
            UPDATE employee_credentials_log
            SET access_password = :plain_pw, email = :email
            WHERE employee_id = :emp_id
            """
        ),
        {"plain_pw": payload.new_password, "email": emp_row["email"], "emp_id": emp_row["id"]},
    )
    if updated_log.rowcount == 0:
        db.execute(
            text(
                """
                INSERT INTO employee_credentials_log
                    (employee_id, name, email, department, role, access_password)
                VALUES
                    (:emp_id, :name, :email, :department, :role, :plain_pw)
                """
            ),
            {
                "emp_id": emp_row["id"],
                "name": emp_row["name"],
                "email": emp_row["email"],
                "department": emp_row["department"] or "General",
                "role": str(emp_row["role"] or "employee").lower(),
                "plain_pw": payload.new_password,
            },
        )

    db.execute(
        text("UPDATE password_reset_otps SET used = 1 WHERE id = :otp_id"),
        {"otp_id": record["id"]},
    )
    db.commit()

    return {"message": "Password reset successfully. You can now sign in with your new password."}