from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/leaves", tags=["Leaves"])


class LeaveCreate(BaseModel):
    employee_id: int
    leave_type: str = Field(default="Casual Leave", max_length=60)
    start_date: date
    end_date: date
    days: int = Field(default=1, ge=1)
    reason: str = Field(default="", max_length=255)


class LeaveStatusUpdate(BaseModel):
    status: str = Field(..., max_length=20)


def ensure_leaves_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS leaves (
                id SERIAL PRIMARY KEY,
                employee_id INT NOT NULL,
                leave_type VARCHAR(60) NOT NULL DEFAULT 'Casual Leave',
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                days INT NOT NULL DEFAULT 1,
                reason VARCHAR(255) DEFAULT '',
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(text("CREATE INDEX IF NOT EXISTS idx_leave_emp ON leaves (employee_id)"))
    db.execute(text("CREATE INDEX IF NOT EXISTS idx_leave_status ON leaves (status)"))
    db.commit()


def _serialize_leave(row) -> dict:
    m = dict(row._mapping)
    return {
        "id": m["id"],
        "employee_id": m["employee_id"],
        "employee_name": m.get("employee_name"),
        "employee_email": m.get("employee_email"),
        "department": m.get("department"),
        "leave_type": m["leave_type"],
        "start_date": str(m["start_date"]),
        "end_date": str(m["end_date"]),
        "days": m["days"],
        "reason": m["reason"] or "",
        "status": m["status"],
        "created_at": str(m["created_at"]) if m.get("created_at") else None,
    }


@router.get("/")
def list_leaves(
    status: Optional[str] = Query(default=None),
    employee_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_leaves_table(db)

    query = """
        SELECT
            l.id,
            l.employee_id,
            e.full_name AS employee_name,
            e.email AS employee_email,
            e.department AS department,
            l.leave_type,
            l.start_date,
            l.end_date,
            
            l.reason,
            l.status,
            l.created_at
        FROM leaves l
        LEFT JOIN employees e ON e.id = l.employee_id
        WHERE 1=1
    """
    params = {}

    if status and status.strip().lower() != "all":
        query += " AND LOWER(l.status) = LOWER(:status)"
        params["status"] = status.strip()

    if employee_id is not None:
        query += " AND l.employee_id = :employee_id"
        params["employee_id"] = employee_id

    query += " ORDER BY l.id DESC"
    rows = db.execute(text(query), params).fetchall()
    return [_serialize_leave(r) for r in rows]


@router.post("/", status_code=201)
def create_leave(
    payload: LeaveCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_leaves_table(db)

    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be before start date.")

    emp = db.execute(
        text("SELECT id, full_name AS name, email, department FROM employees WHERE id = :emp_id"),
        {"emp_id": payload.employee_id},
    ).fetchone()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    computed_days = max(payload.days, (payload.end_date - payload.start_date).days + 1)

    inserted = db.execute(
        text(
            """
            INSERT INTO leaves (employee_id, leave_type, start_date, end_date, days, reason, status)
            VALUES (:employee_id, :leave_type, :start_date, :end_date, :days, :reason, 'pending')
            RETURNING id, employee_id, leave_type, start_date, end_date, days, reason, status, created_at
            """
        ),
        {
            "employee_id": payload.employee_id,
            "leave_type": payload.leave_type.strip() or "Casual Leave",
            "start_date": payload.start_date,
            "end_date": payload.end_date,
            "days": computed_days,
            "reason": payload.reason.strip(),
        },
    ).fetchone()
    db.commit()

    data = dict(inserted._mapping)
    data["employee_name"] = emp._mapping["full_name"]
    data["employee_email"] = emp._mapping["email"]
    data["department"] = emp._mapping["department"]
    return _serialize_leave(type("RowObj", (), {"_mapping": data})())


@router.patch("/{leave_id}/status")
@router.put("/{leave_id}/status")
def update_leave_status(
    leave_id: int,
    payload: LeaveStatusUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_leaves_table(db)

    normalized_status = payload.status.strip().lower()
    if normalized_status not in ("pending", "approved", "rejected"):
        raise HTTPException(status_code=400, detail="Invalid status value.")

    updated = db.execute(
        text(
            """
            UPDATE leaves
            SET status = :status
            WHERE id = :leave_id
            RETURNING id, employee_id, leave_type, start_date, end_date, days, reason, status, created_at
            """
        ),
        {"status": normalized_status, "leave_id": leave_id},
    ).fetchone()
    if not updated:
        raise HTTPException(status_code=404, detail="Leave request not found.")
    db.commit()

    emp = db.execute(
        text("SELECT full_name AS name, email, department FROM employees WHERE id = :emp_id"),
        {"emp_id": updated._mapping["employee_id"]},
    ).fetchone()
    data = dict(updated._mapping)
    if emp:
        data["employee_name"] = emp._mapping["full_name"]
        data["employee_email"] = emp._mapping["email"]
        data["department"] = emp._mapping["department"]
    return _serialize_leave(type("RowObj", (), {"_mapping": data})())