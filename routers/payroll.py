from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from schemas.payroll import PayrollGenerate
from database.connection import get_db

router = APIRouter(prefix="/api/payroll", tags=["Payroll"])


@router.post("/generate")
def generate_payroll(payload: PayrollGenerate, db: Session = Depends(get_db)):
    emp_sql = text("SELECT id, name, salary FROM employees WHERE id = :emp_id")
    employee = db.execute(emp_sql, {"emp_id": payload.employee_id}).mappings().first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    leave_sql = text("""
        SELECT COALESCE(SUM(DATEDIFF(end_date, start_date) + 1), 0) AS total_days
        FROM leaves
        WHERE employee_id = :emp_id
          AND status = 'Approved'
          AND DATE_FORMAT(start_date, '%Y-%m') = :pay_month
    """)
    approved_days = int(
        db.execute(leave_sql, {
            "emp_id": payload.employee_id,
            "pay_month": payload.pay_month
        }).scalar() or 0
    )

    unpaid_days = max(approved_days - payload.free_monthly_leaves, 0)
    base_salary = int(employee["salary"])
    deductions = round((base_salary / 30) * unpaid_days)
    net_salary = max(base_salary - deductions, 0)

    insert_sql = text("""
        INSERT INTO payroll (employee_id, pay_month, base_salary, unpaid_leave_days, deductions, net_salary)
        VALUES (:employee_id, :pay_month, :base_salary, :unpaid_leave_days, :deductions, :net_salary)
    """)
    try:
        db.execute(insert_sql, {
            "employee_id": payload.employee_id,
            "pay_month": payload.pay_month,
            "base_salary": base_salary,
            "unpaid_leave_days": unpaid_days,
            "deductions": deductions,
            "net_salary": net_salary
        })
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=f"Payroll already generated for employee {payload.employee_id} in {payload.pay_month}"
        )

    return {
        "employee_id": employee["id"],
        "employee_name": employee["name"],
        "pay_month": payload.pay_month,
        "base_salary": base_salary,
        "unpaid_leave_days": unpaid_days,
        "deductions": deductions,
        "net_salary": net_salary
    }


@router.get("/{employee_id}")
def get_employee_payroll(employee_id: int, db: Session = Depends(get_db)):
    sql = text("""
        SELECT id, employee_id, pay_month, base_salary, unpaid_leave_days, deductions, net_salary, generated_at
        FROM payroll
        WHERE employee_id = :emp_id
        ORDER BY pay_month DESC
    """)
    return db.execute(sql, {"emp_id": employee_id}).mappings().all()