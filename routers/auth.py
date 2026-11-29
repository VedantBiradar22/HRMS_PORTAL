import base64
import json
import os
import random
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from typing import Optional

import bcrypt
import jwt
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24


def _get_jwt_secret() -> str:
    secret = (os.getenv("JWT_SECRET") or "").strip()
    if len(secret) >= 32:
        return secret
    base = secret or "vedant_hrms_default_jwt_secret_key"
    return (base * 3)[:64]


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)


class VerifyOtpRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    otp: Optional[str] = Field(default=None, max_length=10)
    otp_code: Optional[str] = Field(default=None, max_length=10)


class ResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    otp: Optional[str] = Field(default=None, max_length=10)
    otp_code: Optional[str] = Field(default=None, max_length=10)
    new_password: Optional[str] = Field(default=None, min_length=4, max_length=128)
    password: Optional[str] = Field(default=None, min_length=4, max_length=128)


def ensure_otp_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                id SERIAL PRIMARY KEY,
                email VARCHAR(120) NOT NULL,
                otp_code VARCHAR(10) NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                used BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(text("CREATE INDEX IF NOT EXISTS idx_otp_email ON password_reset_otps (email)"))
    db.execute(
        text(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_name = 'password_reset_otps'
                      AND column_name = 'used'
                      AND data_type = 'smallint'
                ) THEN
                    ALTER TABLE password_reset_otps ALTER COLUMN used DROP DEFAULT;
                    ALTER TABLE password_reset_otps ALTER COLUMN used TYPE BOOLEAN USING (used <> 0);
                    ALTER TABLE password_reset_otps ALTER COLUMN used SET DEFAULT FALSE;
                END IF;
            END $$;
            """
        )
    )
    db.commit()


def _verify_password(plain_password: str, stored_password: Optional[str]) -> bool:
    if not stored_password:
        return False
    stored = stored_password.strip()
    if stored.startswith("$2a$") or stored.startswith("$2b$") or stored.startswith("$2y$"):
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), stored.encode("utf-8"))
        except ValueError:
            return False
    return plain_password == stored


def _hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _create_access_token(emp_row: dict) -> str:
    expire_at = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    payload = {
        "sub": str(emp_row["id"]),
        "user_id": emp_row["id"],
        "email": emp_row["email"],
        "role": emp_row.get("role") or "employee",
        "exp": expire_at,
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=JWT_ALGORITHM)


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated.")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer token.")

    try:
        payload = jwt.decode(token, _get_jwt_secret(), algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired. Please sign in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid authentication token.")

    user_id = payload.get("user_id") or payload.get("sub")
    email = (payload.get("email") or "").strip().lower()

    row = None
    if user_id is not None:
        try:
            row = db.execute(
                text(
                    "SELECT id, name, email, department, role, salary FROM employees WHERE id = :id"
                ),
                {"id": int(user_id)},
            ).fetchone()
        except (ValueError, TypeError):
            row = None

    if not row and email:
        row = db.execute(
            text(
                "SELECT id, name, email, department, role, salary FROM employees WHERE LOWER(email) = LOWER(:email)"
            ),
            {"email": email},
        ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="User not found.")

    return dict(row._mapping)


def _send_otp_email(to_email: str, otp_code: str) -> tuple[bool, Optional[str]]:
    client_id = (os.getenv("GMAIL_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("GMAIL_CLIENT_SECRET") or "").strip()
    refresh_token = (os.getenv("GMAIL_REFRESH_TOKEN") or "").strip()
    sender = (os.getenv("GMAIL_SENDER") or os.getenv("SMTP_FROM") or "").strip()

    if not all([client_id, client_secret, refresh_token, sender]):
        return False, "Gmail API credentials not configured"

    try:
        token_data = urllib.parse.urlencode(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")
        token_req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=token_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(token_req, timeout=15) as resp:
            access_token = json.loads(resp.read().decode("utf-8")).get("access_token")

        if not access_token:
            return False, "Failed to obtain Gmail access token"

        msg = MIMEText(
            f"Hello,\n\n"
            f"Your 6-digit OTP to reset your HRMS Portal password is: {otp_code}\n"
            f"This OTP is valid for 10 minutes.\n\n"
            f"If you did not request this, please ignore this email."
        )
        msg["From"] = sender
        msg["To"] = to_email
        msg["Subject"] = "HRMS Portal — Password Reset OTP"

        raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
        send_payload = json.dumps({"raw": raw_b64}).encode("utf-8")
        send_req = urllib.request.Request(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            data=send_payload,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(send_req, timeout=15) as resp:
            if 200 <= resp.status < 300:
                return True, None
            return False, f"Gmail API returned status {resp.status}"
    except Exception as exc:
        return False, str(exc)


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    clean_email = payload.email.strip().lower()
    row = db.execute(
        text(
            "SELECT id, name, email, department, role, password, salary FROM employees WHERE LOWER(email) = LOWER(:email)"
        ),
        {"email": clean_email},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    emp = dict(row._mapping)
    if not _verify_password(payload.password, emp.get("password")):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = _create_access_token(emp)
    user_obj = {
        "id": emp["id"],
        "name": emp["name"],
        "email": emp["email"],
        "department": emp.get("department") or "Engineering",
        "role": emp.get("role") or "employee",
        "salary": emp.get("salary") if emp.get("salary") is not None else 50000,
    }
    return {
        "access_token": token,
        "token": token,
        "token_type": "bearer",
        "user": user_obj,
        "employee": user_obj,
    }


@router.get("/me")
def get_me(current_user=Depends(get_current_user)):
    return {"user": current_user, "employee": current_user}


@router.post("/forgot-password")
@router.post("/send-otp")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    ensure_otp_table(db)
    clean_email = payload.email.strip().lower()

    emp = db.execute(
        text("SELECT id, name, email FROM employees WHERE LOWER(email) = LOWER(:email)"),
        {"email": clean_email},
    ).fetchone()
    if not emp:
        raise HTTPException(
            status_code=404,
            detail="No employee account found with this email address.",
        )

    otp_code = f"{random.randint(100000, 999999)}"
    expires_at = datetime.utcnow() + timedelta(minutes=10)

    db.execute(
        text("UPDATE password_reset_otps SET used = TRUE WHERE LOWER(email) = LOWER(:email) AND used = FALSE"),
        {"email": clean_email},
    )
    db.execute(
        text(
            """
            INSERT INTO password_reset_otps (email, otp_code, expires_at, used)
            VALUES (:email, :otp_code, :expires_at, FALSE)
            """
        ),
        {"email": clean_email, "otp_code": otp_code, "expires_at": expires_at},
    )
    db.commit()

    sent, smtp_err = _send_otp_email(clean_email, otp_code)
    if sent:
        return {"message": f"6-digit OTP sent to {clean_email}.", "email": clean_email}

    return {
        "message": f"OTP generated for {clean_email} (SMTP notice: {smtp_err}).",
        "email": clean_email,
        "otp_hint": otp_code,
    }


@router.post("/verify-otp")
def verify_otp(payload: VerifyOtpRequest, db: Session = Depends(get_db)):
    ensure_otp_table(db)
    clean_email = payload.email.strip().lower()
    clean_otp = (payload.otp or payload.otp_code or "").strip()

    row = db.execute(
        text(
            """
            SELECT id, expires_at, used
            FROM password_reset_otps
            WHERE LOWER(email) = LOWER(:email)
              AND otp_code = :otp_code
              AND used = FALSE
              AND expires_at > CURRENT_TIMESTAMP
            ORDER BY id DESC
            LIMIT 1
            """
        ),
        {"email": clean_email, "otp_code": clean_otp},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")

    return {"valid": True, "message": "OTP verified successfully."}


@router.post("/reset-password-otp")
@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    ensure_otp_table(db)
    clean_email = payload.email.strip().lower()
    clean_otp = (payload.otp or payload.otp_code or "").strip()
    raw_new_pw = (payload.new_password or payload.password or "").strip()

    if len(raw_new_pw) < 4:
        raise HTTPException(status_code=400, detail="New password must be at least 4 characters.")

    hashed_pw = _hash_password(raw_new_pw)

    if clean_otp:
        otp_row = db.execute(
            text(
                """
                SELECT id
                FROM password_reset_otps
                WHERE LOWER(email) = LOWER(:email)
                  AND otp_code = :otp_code
                  AND used = FALSE
                  AND expires_at > CURRENT_TIMESTAMP
                ORDER BY id DESC
                LIMIT 1
                """
            ),
            {"email": clean_email, "otp_code": clean_otp},
        ).fetchone()
        if not otp_row:
            raise HTTPException(status_code=400, detail="Invalid or expired OTP.")
        db.execute(
            text("UPDATE password_reset_otps SET used = TRUE WHERE id = :id"),
            {"id": otp_row._mapping["id"]},
        )

    updated = db.execute(
        text(
            """
            UPDATE employees
            SET password = :password
            WHERE LOWER(email) = LOWER(:email)
            RETURNING id
            """
        ),
        {"password": hashed_pw, "email": clean_email},
    ).fetchone()
    if not updated:
        raise HTTPException(status_code=404, detail="Employee not found.")

    db.execute(
        text(
            """
            UPDATE employee_credentials_log
            SET access_password = :plain_pw, updated_at = CURRENT_TIMESTAMP
            WHERE LOWER(email) = LOWER(:email)
            """
        ),
        {"plain_pw": raw_new_pw, "email": clean_email},
    )
    db.commit()

    return {"message": "Password reset successful. You can now sign in."}