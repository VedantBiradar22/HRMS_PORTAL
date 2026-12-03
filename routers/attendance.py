from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])


class AttendanceMark(BaseModel):
    employee_id: int
    attendance_date: Optional[date] = None
    status: str = Field(default="present", max_length=30)


def ensure_attendance_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS attendance (
                id SERIAL PRIMARY KEY,
                employee_id INT NOT NULL,
                attendance_date DATE NOT NULL,
                status VARCHAR(30) NOT NULL DEFAULT 'present',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_emp_date ON attendance (employee_id, attendance_date)"
        )
    )
    db.execute(text("CREATE INDEX IF NOT EXISTS idx_emp_id ON attendance (employee_id)"))
    db.execute(
        text("CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance (attendance_date)")
    )
    db.commit()


def _serialize_attendance(row) -> dict:
    m = dict(row._mapping)
    return {
        "id": m["id"],
        "employee_id": m["employee_id"],
        "employee_name": m.get("employee_name"),
        "employee_email": m.get("employee_email"),
        "department": m.get("department"),
        "attendance_date": str(m["attendance_date"]),
        "status": m["status"],
        "created_at": str(m["created_at"]) if m.get("created_at") else None,
    }


@router.get("/")
def list_all_attendance(
    attendance_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_attendance_table(db)

    query = """
        SELECT
            a.id,
            a.employee_id,
            e.full_name AS employee_name,
            e.email AS employee_email,
            e.department AS department,
            a.attendance_date,
            a.status,
            a.created_at
        FROM attendance a
        LEFT JOIN employees e ON e.id = a.employee_id
        WHERE 1=1
    """
    params = {}

    if attendance_date is not None:
        query += " AND a.attendance_date = :attendance_date"
        params["attendance_date"] = attendance_date

    query += " ORDER BY a.attendance_date DESC, a.id DESC"
    rows = db.execute(text(query), params).fetchall()
    return [_serialize_attendance(r) for r in rows]


@router.get("/{employee_id}")
def get_employee_attendance(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_attendance_table(db)

    rows = db.execute(
        text(
            """
            SELECT
                a.id,
                a.employee_id,
                e.full_name AS employee_name,
                e.email AS employee_email,
                e.department AS department,
                a.attendance_date,
                a.status,
                a.created_at
            FROM attendance a
            LEFT JOIN employees e ON e.id = a.employee_id
            WHERE a.employee_id = :employee_id
            ORDER BY a.attendance_date DESC, a.id DESC
            """
        ),
        {"employee_id": employee_id},
    ).fetchall()
    return [_serialize_attendance(r) for r in rows]


@router.post("/mark")
@router.post("/")
def mark_attendance(
    payload: AttendanceMark,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_attendance_table(db)

    emp = db.execute(
        text("SELECT id, full_name AS name, email, department FROM employees WHERE id = :emp_id"),
        {"emp_id": payload.employee_id},
    ).fetchone()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    target_date = payload.attendance_date or date.today()
    normalized_status = payload.status.strip().lower() or "present"

    row = db.execute(
        text(
            """
            INSERT INTO attendance (employee_id, attendance_date, status)
            VALUES (:employee_id, :attendance_date, :status)
            ON CONFLICT (employee_id, attendance_date)
            DO UPDATE SET status = EXCLUDED.status
            RETURNING id, employee_id, attendance_date, status, created_at
            """
        ),
        {
            "employee_id": payload.employee_id,
            "attendance_date": target_date,
            "status": normalized_status,
        },
    ).fetchone()
    db.commit()

    data = dict(row._mapping)
    data["employee_name"] = emp._mapping["full_name"]
    data["employee_email"] = emp._mapping["email"]
    data["department"] = emp._mapping["department"]
    return _serialize_attendance(type("RowObj", (), {"_mapping": data})())