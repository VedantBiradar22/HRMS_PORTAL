from datetime import date as dt_date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


class AttendanceCreate(BaseModel):
    employee_id: int = Field(..., ge=1)
    record_date: Optional[str] = None
    date: Optional[str] = None
    status: str = Field(default="present")


def ensure_attendance_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                id INT AUTO_INCREMENT PRIMARY KEY,
                employee_id INT NOT NULL,
                record_date DATE NOT NULL,
                status VARCHAR(30) NOT NULL DEFAULT 'present',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_emp_date (employee_id, record_date),
                INDEX idx_emp_id (employee_id),
                INDEX idx_record_date (record_date)
            )
            """
        )
    )
    db.commit()


def _normalize_date(raw: Optional[str]) -> str:
    if not raw:
        return dt_date.today().isoformat()
    cleaned = str(raw).strip()[:10]
    try:
        return dt_date.fromisoformat(cleaned).isoformat()
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid date format. Use YYYY-MM-DD.",
        )


@router.get("/")
def list_all_attendance(
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_attendance_table(db)
    rows = db.execute(
        text(
            """
            SELECT id, employee_id, DATE_FORMAT(record_date, '%Y-%m-%d') AS record_date, status
            FROM attendance
            ORDER BY record_date DESC, id DESC
            """
        )
    ).mappings().all()

    return [
        {
            "id": int(r["id"]),
            "employee_id": int(r["employee_id"]),
            "emp_id": int(r["employee_id"]),
            "record_date": str(r["record_date"]),
            "date": str(r["record_date"]),
            "status": str(r["status"] or "present").lower(),
        }
        for r in rows
    ]


@router.get("/{employee_id}")
def get_employee_attendance(
    employee_id: int,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_attendance_table(db)
    rows = db.execute(
        text(
            """
            SELECT id, employee_id, DATE_FORMAT(record_date, '%Y-%m-%d') AS record_date, status
            FROM attendance
            WHERE employee_id = :emp_id
            ORDER BY record_date DESC, id DESC
            """
        ),
        {"emp_id": employee_id},
    ).mappings().all()

    return [
        {
            "id": int(r["id"]),
            "employee_id": int(r["employee_id"]),
            "emp_id": int(r["employee_id"]),
            "record_date": str(r["record_date"]),
            "date": str(r["record_date"]),
            "status": str(r["status"] or "present").lower(),
        }
        for r in rows
    ]


@router.post("/", status_code=status.HTTP_201_CREATED)
def mark_attendance(
    payload: AttendanceCreate,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_attendance_table(db)

    emp = db.execute(
        text("SELECT id FROM employees WHERE id = :emp_id"),
        {"emp_id": payload.employee_id},
    ).first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee #{payload.employee_id} not found.",
        )

    target_date = _normalize_date(payload.record_date or payload.date)
    clean_status = str(payload.status or "present").strip().lower()
    if clean_status not in ("present", "half-day", "half_day", "absent"):
        clean_status = "present"

    existing = db.execute(
        text(
            """
            SELECT id
            FROM attendance
            WHERE employee_id = :emp_id AND record_date = :rec_date
            LIMIT 1
            """
        ),
        {"emp_id": payload.employee_id, "rec_date": target_date},
    ).mappings().first()

    if existing:
        db.execute(
            text("UPDATE attendance SET status = :status WHERE id = :rec_id"),
            {"status": clean_status, "rec_id": existing["id"]},
        )
        db.commit()
        rec_id = int(existing["id"])
    else:
        res = db.execute(
            text(
                """
                INSERT INTO attendance (employee_id, record_date, status)
                VALUES (:emp_id, :rec_date, :status)
                """
            ),
            {
                "emp_id": payload.employee_id,
                "rec_date": target_date,
                "status": clean_status,
            },
        )
        db.commit()
        rec_id = int(res.lastrowid)

    return {
        "id": rec_id,
        "employee_id": int(payload.employee_id),
        "emp_id": int(payload.employee_id),
        "record_date": target_date,
        "date": target_date,
        "status": clean_status,
    }