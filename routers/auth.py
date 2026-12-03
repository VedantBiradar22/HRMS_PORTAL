import json
import os
import random
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db

load_dotenv()

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
security = HTTPBearer(auto_error=False)

JWT_SECRET = os.getenv("JWT_SECRET", "hrms-super-secret-jwt-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
DEFAULT_MAIL_SENDER = "veduuuuuuuuuuu18@gmail.com"
DEFAULT_MAIL_SENDER_NAME = "HRMS Portal"


class LoginRequest(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class VerifyOtpRequest(BaseModel):
    email: EmailStr
    otp: str


class ResetPasswordOtpRequest(BaseModel):
    email: EmailStr
    otp: str
    new_password: str


def _hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_password(plain_password: str, stored_password: str) -> bool:
    if not stored_password:
        return False
    if stored_password.startswith("$2b$") or stored_password.startswith("$2a$"):
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), stored_password.encode("utf-8"))
        except ValueError:
            return False
    return plain_password == stored_password


def _create_access_token(emp_id: int, email: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {
        "sub": str(emp_id),
        "email": email,
        "role": role,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db: Session = Depends(get_db),
):
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        emp_id = int(payload.get("sub"))
    except (jwt.PyJWTError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    row = db.execute(
        text(
            """
            SELECT id, full_name, email, department, designation, role, salary, is_active
            FROM employees
            WHERE id = :emp_id
            """
        ),
        {"emp_id": emp_id},
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=401, detail="Employee not found")
    if row.get("is_active") is False:
        raise HTTPException(status_code=403, detail="Employee account is inactive")

    return {
        "id": row["id"],
        "name": row["full_name"],
        "full_name": row["full_name"],
        "email": row["email"],
        "department": row["department"] or "Engineering",
        "designation": row["designation"] or "",
        "role": row["role"] or "employee",
        "salary": float(row["salary"]) if row["salary"] is not None else 0.0,
    }


def _ensure_otp_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                id SERIAL PRIMARY KEY,
                email VARCHAR(120) NOT NULL,
                otp_code VARCHAR(10) NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                used BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()


def _send_otp_email(to_email: str, otp_code: str) -> tuple[bool, str | None]:
    load_dotenv()
    api_key = (os.getenv("BREVO_API_KEY") or "").strip()
    sender_email = (os.getenv("MAIL_SENDER") or DEFAULT_MAIL_SENDER).strip()
    sender_name = (os.getenv("MAIL_SENDER_NAME") or DEFAULT_MAIL_SENDER_NAME).strip()

    if not api_key:
        return False, "BREVO_API_KEY is not configured in environment"

    payload = {
        "sender": {
            "name": sender_name,
            "email": sender_email,
        },
        "to": [
            {
                "email": to_email,
            }
        ],
        "subject": "HRMS Portal — Password Reset OTP",
        "textContent": (
            f"Your OTP for HRMS Portal password reset is: {otp_code}\n\n"
            f"This OTP is valid for 10 minutes. Do not share it with anyone."
        ),
        "htmlContent": (
            "<div style='font-family: Arial, sans-serif; line-height: 1.5;'>"
            "<h2>HRMS Portal — Password Reset OTP</h2>"
            f"<p>Your 6-digit OTP is: <strong style='font-size: 20px; letter-spacing: 3px;'>{otp_code}</strong></p>"
            "<p>This OTP is valid for <strong>10 minutes</strong>. If you did not request this, ignore this email.</p>"
            "</div>"
        ),
    }

    req = urllib.request.Request(
        BREVO_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if 200 <= resp.status < 300:
                return True, None
            return False, f"Brevo returned HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            pass
        return False, f"HTTP Error {exc.code}: {exc.reason} {body}".strip()
    except Exception as exc:
        return False, str(exc)


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    row = db.execute(
        text(
            """
            SELECT id, full_name, email, password, department, designation, role, salary, is_active
            FROM employees
            WHERE LOWER(email) = :email
            """
        ),
        {"email": email},
    ).mappings().first()

    if not row or not _verify_password(payload.password, row["password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if row.get("is_active") is False:
        raise HTTPException(status_code=403, detail="Employee account is inactive")

    token = _create_access_token(row["id"], row["email"], row["role"] or "employee")
    return {
        "access_token": token,
        "token_type": "bearer",
        "employee": {
            "id": row["id"],
            "name": row["full_name"],
            "full_name": row["full_name"],
            "email": row["email"],
            "department": row["department"] or "Engineering",
            "designation": row["designation"] or "",
            "role": row["role"] or "employee",
            "salary": float(row["salary"]) if row["salary"] is not None else 0.0,
        },
    }


@router.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    return current_user


def _issue_otp(email_raw: str, db: Session):
    email = email_raw.strip().lower()
    emp = db.execute(
        text("SELECT id, email FROM employees WHERE LOWER(email) = :email"),
        {"email": email},
    ).mappings().first()

    if not emp:
        raise HTTPException(status_code=404, detail="No employee account found with this email address.")

    _ensure_otp_table(db)

    otp_code = f"{random.randint(100000, 999999)}"
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=10)).replace(tzinfo=None)

    db.execute(
        text("UPDATE password_reset_otps SET used = TRUE WHERE LOWER(email) = :email AND used = FALSE"),
        {"email": email},
    )
    db.execute(
        text(
            """
            INSERT INTO password_reset_otps (email, otp_code, expires_at, used)
            VALUES (:email, :otp_code, :expires_at, FALSE)
            """
        ),
        {
            "email": email,
            "otp_code": otp_code,
            "expires_at": expires_at,
        },
    )
    db.commit()

    sent, err = _send_otp_email(email, otp_code)
    if not sent:
        raise HTTPException(status_code=502, detail=f"Failed to send OTP email: {err}")

    return {"message": f"6-digit OTP sent to {email}.", "email": email}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    return _issue_otp(payload.email, db)


@router.post("/send-otp")
def send_otp(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    return _issue_otp(payload.email, db)


@router.post("/verify-otp")
def verify_otp(payload: VerifyOtpRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    otp = payload.otp.strip()
    _ensure_otp_table(db)

    row = db.execute(
        text(
            """
            SELECT id, expires_at, used
            FROM password_reset_otps
            WHERE LOWER(email) = :email AND otp_code = :otp
            ORDER BY id DESC
            LIMIT 1
            """
        ),
        {"email": email, "otp": otp},
    ).mappings().first()

    if not row or row["used"]:
        raise HTTPException(status_code=400, detail="Invalid or already used OTP")

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if row["expires_at"] < now_utc:
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new one.")

    return {"valid": True, "message": "OTP verified successfully."}


def _apply_password_reset(email_raw: str, otp_raw: str, new_password: str, db: Session):
    email = email_raw.strip().lower()
    otp = otp_raw.strip()

    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters long.")

    _ensure_otp_table(db)

    row = db.execute(
        text(
            """
            SELECT id, expires_at, used
            FROM password_reset_otps
            WHERE LOWER(email) = :email AND otp_code = :otp
            ORDER BY id DESC
            LIMIT 1
            """
        ),
        {"email": email, "otp": otp},
    ).mappings().first()

    if not row or row["used"]:
        raise HTTPException(status_code=400, detail="Invalid or already used OTP")

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if row["expires_at"] < now_utc:
        raise HTTPException(status_code=400, detail="OTP has expired. Please request a new one.")

    hashed = _hash_password(new_password)

    updated = db.execute(
        text("UPDATE employees SET password = :password WHERE LOWER(email) = :email"),
        {"password": hashed, "email": email},
    )
    if updated.rowcount == 0:
        raise HTTPException(status_code=404, detail="Employee account not found")

    db.execute(
        text(
            """
            INSERT INTO employee_credentials_log (email, access_password, updated_at)
            VALUES (:email, :access_password, CURRENT_TIMESTAMP)
            ON CONFLICT (email) DO UPDATE
            SET access_password = EXCLUDED.access_password,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {"email": email, "access_password": new_password},
    )

    db.execute(
        text("UPDATE password_reset_otps SET used = TRUE WHERE id = :id"),
        {"id": row["id"]},
    )
    db.commit()

    return {"message": "Password reset successful. You can now log in with your new password."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordOtpRequest, db: Session = Depends(get_db)):
    return _apply_password_reset(payload.email, payload.otp, payload.new_password, db)


@router.post("/reset-password-otp")
def reset_password_otp(payload: ResetPasswordOtpRequest, db: Session = Depends(get_db)):
    return _apply_password_reset(payload.email, payload.otp, payload.new_password, db)
