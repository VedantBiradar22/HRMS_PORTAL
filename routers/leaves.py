from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas.leaves import LeaveCreate
from schemas.leave_status import LeaveStatusUpdate
from database.connection import get_db

router = APIRouter(prefix="/api/leaves", tags=["Leaves"])


@router.post("/")
def apply_leave(leave: LeaveCreate, db: Session = Depends(get_db)):
    if leave.end_date < leave.start_date:
        raise HTTPException(status_code=400, detail="end_date cannot be before start_date")

    check_sql = text("SELECT id FROM employees WHERE id = :emp_id")
    employee = db.execute(check_sql, {"emp_id": leave.employee_id}).fetchone()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee ID does not exist")

    insert_sql = text("""
        INSERT INTO leaves (employee_id, start_date, end_date, reason, status)
        VALUES (:employee_id, :start_date, :end_date, :reason, 'Pending')
    """)
    db.execute(insert_sql, leave.model_dump())
    db.commit()
    return {"message": f"Leave request submitted for employee {leave.employee_id}"}


@router.get("/")
def list_leaves(status: Optional[str] = None, db: Session = Depends(get_db)):
    base_query = """
        SELECT l.id, l.employee_id, e.name AS employee_name, l.start_date, l.end_date, l.reason, l.status
        FROM leaves l
        INNER JOIN employees e ON l.employee_id = e.id
        WHERE 1=1
    """
    params = {}

    if status:
        base_query += " AND l.status = :status"
        params["status"] = status

    base_query += " ORDER BY l.start_date DESC"

    return db.execute(text(base_query), params).mappings().all()


@router.get("/{employee_id}")
def get_employee_leaves(employee_id: int, db: Session = Depends(get_db)):
    sql = text("""
        SELECT id, employee_id, start_date, end_date, reason, status
        FROM leaves
        WHERE employee_id = :emp_id
        ORDER BY start_date DESC
    """)
    return db.execute(sql, {"emp_id": employee_id}).mappings().all()


@router.patch("/{leave_id}/status")
def update_leave_status(leave_id: int, payload: LeaveStatusUpdate, db: Session = Depends(get_db)):
    sql = text("""
        UPDATE leaves
        SET status = :status
        WHERE id = :leave_id
    """)
    result = db.execute(sql, {
        "status": payload.status,
        "leave_id": leave_id
    })
    db.commit()

    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Leave record not found")

    return {"message": f"Leave {leave_id} marked as {payload.status}"}

@router.delete("/{leave_id}")
def delete_leave(leave_id: int, db: Session = Depends(get_db)):
    sql = text("DELETE FROM leaves WHERE id = :leave_id")
    result = db.execute(sql, {"leave_id": leave_id})
    db.commit()

    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Leave record not found")

    return {"message": f"Leave {leave_id} deleted successfully"}