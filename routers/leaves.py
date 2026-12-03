from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/leaves", tags=["Leaves"])


class LeaveCreateRequest(BaseModel):
    employee_id: int
    leave_type: str
    start_date: date
    end_date: date
    reason: Optional[str] = ""


class LeaveStatusUpdateRequest(BaseModel):
    status: str


def _ensure_leaves_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS leaves (
                id SERIAL PRIMARY KEY,
                employee_id INTEGER NOT NULL,
                employee_email VARCHAR(255),
                leave_type VARCHAR(100) NOT NULL,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                reason TEXT,
                status VARCHAR(50) NOT NULL DEFAULT 'pending',
                created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()


def _calc_days(start_dt: Optional[date], end_dt: Optional[date]) -> int:
    if start_dt and end_dt:
        diff = (end_dt - start_dt).days + 1
        return diff if diff > 0 else 1
    return 1


def _serialize_leave(row_map: dict) -> dict:
    s_date = row_map.get("start_date")
    e_date = row_map.get("end_date")
    created = row_map.get("created_at")
    return {
        "id": row_map.get("id"),
        "employee_id": row_map.get("employee_id"),
        "employee_name": row_map.get("employee_name"),
        "employee_email": row_map.get("employee_email"),
        "department": row_map.get("department"),
        "leave_type": row_map.get("leave_type"),
        "start_date": str(s_date) if s_date is not None else None,
        "end_date": str(e_date) if e_date is not None else None,
        "days": _calc_days(s_date, e_date),
        "reason": row_map.get("reason") or "",
        "status": row_map.get("status") or "pending",
        "created_at": str(created) if created is not None else None,
    }


@router.get("/")
def list_leaves(
    employee_id: Optional[int] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_leaves_table(db)

    query = """
        SELECT
            l.id,
            l.employee_id,
            e.full_name AS employee_name,
            COALESCE(l.employee_email, e.email) AS employee_email,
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
    params: dict = {}

    if employee_id is not None:
        query += " AND l.employee_id = :employee_id"
        params["employee_id"] = employee_id

    if status is not None and status.strip():
        query += " AND LOWER(l.status) = LOWER(:status)"
        params["status"] = status.strip()

    query += " ORDER BY l.id DESC"

    rows = db.execute(text(query), params).mappings().all()
    return [_serialize_leave(dict(r)) for r in rows]


@router.get("/balance/{employee_id}")
def get_leave_balance(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_leaves_table(db)

    emp = (
        db.execute(
            text("SELECT id, full_name, email FROM employees WHERE id = :emp_id"),
            {"emp_id": employee_id},
        )
        .mappings()
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    rows = (
        db.execute(
            text(
                """
                SELECT leave_type, start_date, end_date, status
                FROM leaves
                WHERE employee_id = :emp_id
                """
            ),
            {"emp_id": employee_id},
        )
        .mappings()
        .all()
    )

    allocations = {
        "Casual Leave": 12,
        "Sick Leave": 10,
        "Earned Leave": 15,
    }
    used = {
        "Casual Leave": 0,
        "Sick Leave": 0,
        "Earned Leave": 0,
    }

    for r in rows:
        if (r.get("status") or "").lower() == "approved":
            l_type = r.get("leave_type") or "Casual Leave"
            days_count = _calc_days(r.get("start_date"), r.get("end_date"))
            if l_type in used:
                used[l_type] += days_count
            else:
                used[l_type] = days_count
                allocations.setdefault(l_type, 10)

    total_allocated = sum(allocations.values())
    total_used = sum(used.values())

    return {
        "employee_id": employee_id,
        "employee_name": emp["full_name"],
        "total_allocated": total_allocated,
        "total_used": total_used,
        "total_remaining": max(0, total_allocated - total_used),
        "balances": {
            k: {
                "allocated": allocations[k],
                "used": used[k],
                "remaining": max(0, allocations[k] - used[k]),
            }
            for k in allocations
        },
    }


@router.get("/balance")
def get_leave_balance_query(
    employee_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return get_leave_balance(employee_id=employee_id, db=db, current_user=current_user)


@router.post("/")
def apply_leave(
    payload: LeaveCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_leaves_table(db)

    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=400, detail="End date cannot be earlier than start date")

    emp = (
        db.execute(
            text("SELECT id, full_name, email, department FROM employees WHERE id = :emp_id"),
            {"emp_id": payload.employee_id},
        )
        .mappings()
        .first()
    )
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    row = (
        db.execute(
            text(
                """
                INSERT INTO leaves (
                    employee_id,
                    employee_email,
                    leave_type,
                    start_date,
                    end_date,
                    reason,
                    status
                )
                VALUES (
                    :employee_id,
                    :employee_email,
                    :leave_type,
                    :start_date,
                    :end_date,
                    :reason,
                    'pending'
                )
                RETURNING
                    id,
                    employee_id,
                    employee_email,
                    leave_type,
                    start_date,
                    end_date,
                    reason,
                    status,
                    created_at
                """
            ),
            {
                "employee_id": payload.employee_id,
                "employee_email": emp["email"],
                "leave_type": payload.leave_type.strip(),
                "start_date": payload.start_date,
                "end_date": payload.end_date,
                "reason": (payload.reason or "").strip(),
            },
        )
        .mappings()
        .first()
    )
    db.commit()

    data = dict(row)
    data["employee_name"] = emp["full_name"]
    data["department"] = emp["department"]
    return _serialize_leave(data)


def _update_leave_status(leave_id: int, new_status: str, db: Session) -> dict:
    _ensure_leaves_table(db)

    clean_status = new_status.strip().lower()
    if clean_status not in {"approved", "rejected", "pending"}:
        raise HTTPException(status_code=400, detail="Status must be approved, rejected, or pending")

    updated = (
        db.execute(
            text(
                """
                UPDATE leaves
                SET status = :status
                WHERE id = :leave_id
                RETURNING
                    id,
                    employee_id,
                    employee_email,
                    leave_type,
                    start_date,
                    end_date,
                    reason,
                    status,
                    created_at
                """
            ),
            {"status": clean_status, "leave_id": leave_id},
        )
        .mappings()
        .first()
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Leave request not found")

    db.commit()

    emp = (
        db.execute(
            text("SELECT full_name, email, department FROM employees WHERE id = :emp_id"),
            {"emp_id": updated["employee_id"]},
        )
        .mappings()
        .first()
    )

    data = dict(updated)
    if emp:
        data["employee_name"] = emp["full_name"]
        data["department"] = emp["department"]
    return _serialize_leave(data)


@router.put("/{leave_id}/status")
@router.patch("/{leave_id}/status")
def set_leave_status(
    leave_id: int,
    payload: LeaveStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return _update_leave_status(leave_id, payload.status, db)


@router.put("/{leave_id}/approve")
@router.patch("/{leave_id}/approve")
@router.post("/{leave_id}/approve")
def approve_leave(
    leave_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return _update_leave_status(leave_id, "approved", db)


@router.put("/{leave_id}/reject")
@router.patch("/{leave_id}/reject")
@router.post("/{leave_id}/reject")
def reject_leave(
    leave_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return _update_leave_status(leave_id, "rejected", db)