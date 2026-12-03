from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


class AttendanceMarkRequest(BaseModel):
    employee_id: int
    status: str = "present"
    attendance_date: Optional[date] = None
    check_in_time: Optional[str] = None
    check_out_time: Optional[str] = None


def _ensure_attendance_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                id SERIAL PRIMARY KEY,
                employee_id INTEGER NOT NULL,
                employee_email VARCHAR(255) NOT NULL,
                attendance_date DATE NOT NULL,
                status VARCHAR(50) NOT NULL DEFAULT 'present',
                check_in_time VARCHAR(50),
                check_out_time VARCHAR(50),
                created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_emp_date
            ON attendance (employee_id, attendance_date)
            """
        )
    )
    db.execute(
        text(
            """
            CREATE INDEX IF NOT EXISTS idx_attendance_date
            ON attendance (attendance_date)
            """
        )
    )
    db.commit()


def _serialize_attendance(row_mapping: dict) -> dict:
    att_date = row_mapping.get("attendance_date")
    created = row_mapping.get("created_at")
    return {
        "id": row_mapping.get("id"),
        "employee_id": row_mapping.get("employee_id"),
        "employee_name": row_mapping.get("employee_name"),
        "employee_email": row_mapping.get("employee_email"),
        "department": row_mapping.get("department"),
        "attendance_date": str(att_date) if att_date is not None else None,
        "status": row_mapping.get("status"),
        "check_in_time": row_mapping.get("check_in_time"),
        "check_out_time": row_mapping.get("check_out_time"),
        "created_at": str(created) if created is not None else None,
    }


@router.get("/")
def list_attendance(
    employee_id: Optional[int] = Query(default=None),
    attendance_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_attendance_table(db)

    query = """
        SELECT
            a.id,
            a.employee_id,
            e.full_name AS employee_name,
            COALESCE(a.employee_email, e.email) AS employee_email,
            e.department AS department,
            a.attendance_date,
            a.status,
            a.check_in_time,
            a.check_out_time,
            a.created_at
        FROM attendance a
        LEFT JOIN employees e ON e.id = a.employee_id
        WHERE 1=1
    """
    params: dict = {}

    if employee_id is not None:
        query += " AND a.employee_id = :employee_id"
        params["employee_id"] = employee_id

    if attendance_date is not None:
        query += " AND a.attendance_date = :attendance_date"
        params["attendance_date"] = attendance_date

    query += " ORDER BY a.attendance_date DESC, a.id DESC"

    rows = db.execute(text(query), params).mappings().all()
    return [_serialize_attendance(dict(r)) for r in rows]


@router.get("/today")
def get_today_attendance(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_attendance_table(db)
    today_val = date.today()

    rows = (
        db.execute(
            text(
                """
                SELECT
                    a.id,
                    a.employee_id,
                    e.full_name AS employee_name,
                    COALESCE(a.employee_email, e.email) AS employee_email,
                    e.department AS department,
                    a.attendance_date,
                    a.status,
                    a.check_in_time,
                    a.check_out_time,
                    a.created_at
                FROM attendance a
                LEFT JOIN employees e ON e.id = a.employee_id
                WHERE a.attendance_date = :today_val
                ORDER BY a.id DESC
                """
            ),
            {"today_val": today_val},
        )
        .mappings()
        .all()
    )
    return [_serialize_attendance(dict(r)) for r in rows]


@router.post("/")
def mark_attendance(
    payload: AttendanceMarkRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_attendance_table(db)

    emp = (
        db.execute(
            text(
                """
                SELECT id, full_name, email, department
                FROM employees
                WHERE id = :emp_id
                """
            ),
            {"emp_id": payload.employee_id},
        )
        .mappings()
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    target_date = payload.attendance_date or date.today()
    clean_status = (payload.status or "present").strip().lower()

    row = (
        db.execute(
            text(
                """
                INSERT INTO attendance (
                    employee_id,
                    employee_email,
                    attendance_date,
                    status,
                    check_in_time,
                    check_out_time
                )
                VALUES (
                    :employee_id,
                    :employee_email,
                    :attendance_date,
                    :status,
                    :check_in_time,
                    :check_out_time
                )
                ON CONFLICT (employee_id, attendance_date)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    employee_email = EXCLUDED.employee_email,
                    check_in_time = COALESCE(EXCLUDED.check_in_time, attendance.check_in_time),
                    check_out_time = COALESCE(EXCLUDED.check_out_time, attendance.check_out_time)
                RETURNING
                    id,
                    employee_id,
                    employee_email,
                    attendance_date,
                    status,
                    check_in_time,
                    check_out_time,
                    created_at
                """
            ),
            {
                "employee_id": payload.employee_id,
                "employee_email": emp["email"],
                "attendance_date": target_date,
                "status": clean_status,
                "check_in_time": payload.check_in_time,
                "check_out_time": payload.check_out_time,
            },
        )
        .mappings()
        .first()
    )
    db.commit()

    record = dict(row)
    record["employee_name"] = emp["full_name"]
    record["department"] = emp["department"]
    return _serialize_attendance(record)