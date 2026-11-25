from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas.attendance import AttendanceCreate
from database.connection import get_db

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])

@router.post("/")
def mark_attendance(record: AttendanceCreate, db: Session = Depends(get_db)):
    # 1. Verify the employee actually exists in the DB
    check_sql = text("SELECT id FROM employees WHERE id = :emp_id")
    employee = db.execute(check_sql, {"emp_id": record.employee_id}).fetchone()
    
    if not employee:
        raise HTTPException(status_code=404, detail="Employee ID does not exist in the database")

    # 2. Insert the attendance record
    insert_sql = text("""
        INSERT INTO attendance (employee_id, record_date, status)
        VALUES (:employee_id, :record_date, :status)
    """)
    db.execute(insert_sql, record.model_dump())
    db.commit()
    
    return {"message": f"Attendance marked for employee {record.employee_id}"}

@router.get("/{employee_id}")
def get_employee_attendance(employee_id: int, db: Session = Depends(get_db)):
    # Fetch all attendance records for a specific person
    sql = text("SELECT id, record_date, status FROM attendance WHERE employee_id = :emp_id ORDER BY record_date DESC")
    result = db.execute(sql, {"emp_id": employee_id}).mappings().all()
    
    return result