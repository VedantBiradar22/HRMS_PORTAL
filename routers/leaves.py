from datetime import date as dt_date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user, require_admin

router = APIRouter(prefix="/api/leaves", tags=["Leaves"])

DEFAULT_LEAVE_QUOTA = {
    "Casual Leave": 12,
    "Sick Leave": 10,
    "Earned Leave": 15,
}


class LeaveApplyRequest(BaseModel):
    employee_id: int = Field(..., ge=1)
    leave_type: str = Field(default="Casual Leave", min_length=1, max_length=60)
    start_date: str
    end_date: str
    reason: Optional[str] = Field(default="")


class LeaveStatusUpdate(BaseModel):
    status: Literal["pending", "approved", "rejected"]


def ensure_leaves_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS leaves (
                id INT AUTO_INCREMENT PRIMARY KEY,
                employee_id INT NOT NULL,
                leave_type VARCHAR(60) NOT NULL DEFAULT 'Casual Leave',
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                days INT NOT NULL DEFAULT 1,
                reason VARCHAR(255) DEFAULT '',
                status VARCHAR(20) NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_leave_emp (employee_id),
                INDEX idx_leave_status (status)
            )
            """
        )
    )
    db.commit()


def _parse_range_days(start_str: str, end_str: str) -> tuple[str, str, int]:
    try:
        s_date = dt_date.fromisoformat(str(start_str).strip()[:10])
        e_date = dt_date.fromisoformat(str(end_str).strip()[:10])
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dates must be in YYYY-MM-DD format.",
        )
    if e_date < s_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End date cannot be earlier than start date.",
        )
    days = (e_date - s_date).days + 1
    return s_date.isoformat(), e_date.isoformat(), days


@router.get("/")
def list_leaves(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    ensure_leaves_table(db)
    is_admin = str(current_user.get("role") or "").lower() == "admin"

    if is_admin:
        rows = db.execute(
            text(
                """
                SELECT
                    id,
                    employee_id,
                    leave_type,
                    DATE_FORMAT(start_date, '%Y-%m-%d') AS start_date,
                    DATE_FORMAT(end_date, '%Y-%m-%d') AS end_date,
                    days,
                    reason,
                    status
                FROM leaves
                ORDER BY id DESC
                """
            )
        ).mappings().all()
    else:
        rows = db.execute(
            text(
                """
                SELECT
                    id,
                    employee_id,
                    leave_type,
                    DATE_FORMAT(start_date, '%Y-%m-%d') AS start_date,
                    DATE_FORMAT(end_date, '%Y-%m-%d') AS end_date,
                    days,
                    reason,
                    status
                FROM leaves
                WHERE employee_id = :emp_id
                ORDER BY id DESC
                """
            ),
            {"emp_id": int(current_user["employee_id"])},
        ).mappings().all()

    return [
        {
            "id": int(r["id"]),
            "employee_id": int(r["employee_id"]),
            "leave_type": r["leave_type"],
            "start_date": str(r["start_date"]),
            "end_date": str(r["end_date"]),
            "days": int(r["days"] or 1),
            "reason": r["reason"] or "",
            "status": str(r["status"] or "pending").lower(),
        }
        for r in rows
    ]


@router.get("/balance/{employee_id}")
def get_leave_balance(
    employee_id: int,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_leaves_table(db)
    emp = db.execute(
        text("SELECT id, name FROM employees WHERE id = :emp_id"),
        {"emp_id": employee_id},
    ).mappings().first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee #{employee_id} not found.",
        )

    used_rows = db.execute(
        text(
            """
            SELECT leave_type, COALESCE(SUM(days), 0) AS used_days
            FROM leaves
            WHERE employee_id = :emp_id AND LOWER(status) = 'approved'
            GROUP BY leave_type
            """
        ),
        {"emp_id": employee_id},
    ).mappings().all()

    used_map = {str(r["leave_type"]): int(r["used_days"] or 0) for r in used_rows}
    remaining = {}
    for l_type, quota in DEFAULT_LEAVE_QUOTA.items():
        used = used_map.get(l_type, 0)
        remaining[l_type] = max(0, quota - used)

    return {
        "employee_id": int(emp["id"]),
        "employee_name": emp["name"],
        "quota": DEFAULT_LEAVE_QUOTA,
        "used_approved_days": used_map,
        "remaining_days": remaining,
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def apply_leave(
    payload: LeaveApplyRequest,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_leaves_table(db)
    emp = db.execute(
        text("SELECT id FROM employees WHERE id = :emp_id"),
        {"emp_id": payload.employee_id},
    ).first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee #{payload.employee_id} not found.",
        )

    s_iso, e_iso, days = _parse_range_days(payload.start_date, payload.end_date)
    l_type = payload.leave_type.strip() or "Casual Leave"

    res = db.execute(
        text(
            """
            INSERT INTO leaves (employee_id, leave_type, start_date, end_date, days, reason, status)
            VALUES (:emp_id, :leave_type, :start_date, :end_date, :days, :reason, 'pending')
            """
        ),
        {
            "emp_id": payload.employee_id,
            "leave_type": l_type,
            "start_date": s_iso,
            "end_date": e_iso,
            "days": days,
            "reason": (payload.reason or "").strip(),
        },
    )
    db.commit()
    new_id = int(res.lastrowid)

    return {
        "id": new_id,
        "employee_id": int(payload.employee_id),
        "leave_type": l_type,
        "start_date": s_iso,
        "end_date": e_iso,
        "days": days,
        "reason": (payload.reason or "").strip(),
        "status": "pending",
    }


@router.patch("/{leave_id}/status")
def update_leave_status(
    leave_id: int,
    payload: LeaveStatusUpdate,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
):
    ensure_leaves_table(db)
    existing = db.execute(
        text("SELECT id FROM leaves WHERE id = :leave_id"),
        {"leave_id": leave_id},
    ).first()
    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Leave request #{leave_id} not found.",
        )

    db.execute(
        text("UPDATE leaves SET status = :status WHERE id = :leave_id"),
        {"status": payload.status.lower(), "leave_id": leave_id},
    )
    db.commit()

    row = db.execute(
        text(
            """
            SELECT
                id,
                employee_id,
                leave_type,
                DATE_FORMAT(start_date, '%Y-%m-%d') AS start_date,
                DATE_FORMAT(end_date, '%Y-%m-%d') AS end_date,
                days,
                reason,
                status
            FROM leaves
            WHERE id = :leave_id
            """
        ),
        {"leave_id": leave_id},
    ).mappings().first()

    return dict(row)


@router.delete("/{leave_id}", status_code=status.HTTP_200_OK)
def delete_leave(
    leave_id: int,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_leaves_table(db)
    res = db.execute(
        text("DELETE FROM leaves WHERE id = :leave_id"),
        {"leave_id": leave_id},
    )
    db.commit()
    if res.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Leave request #{leave_id} not found.",
        )
    return {"message": f"Leave request #{leave_id} deleted."}