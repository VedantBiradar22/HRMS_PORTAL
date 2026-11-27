from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user, require_admin

router = APIRouter(prefix="/api/payroll", tags=["Payroll"])


class PayrollGenerateRequest(BaseModel):
    employee_id: int = Field(..., ge=1)
    month: str = Field(..., min_length=4, max_length=20)
    basic_salary: Optional[float] = None
    salary: Optional[float] = None


def ensure_payroll_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS payroll_slips (
                id INT AUTO_INCREMENT PRIMARY KEY,
                employee_id INT NOT NULL,
                month VARCHAR(20) NOT NULL,
                basic_salary INT NOT NULL DEFAULT 0,
                gross_salary INT NOT NULL DEFAULT 0,
                deductions INT NOT NULL DEFAULT 0,
                net_salary INT NOT NULL DEFAULT 0,
                status VARCHAR(20) NOT NULL DEFAULT 'paid',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_payroll_emp (employee_id)
            )
            """
        )
    )
    db.commit()


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_payroll(
    payload: PayrollGenerateRequest,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
):
    ensure_payroll_table(db)

    emp = db.execute(
        text("SELECT id, name, salary FROM employees WHERE id = :emp_id"),
        {"emp_id": payload.employee_id},
    ).mappings().first()
    if not emp:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee #{payload.employee_id} not found.",
        )

    base_val = payload.basic_salary if payload.basic_salary is not None else payload.salary
    if base_val is None or float(base_val) <= 0:
        base_val = float(emp["salary"] or 0)

    basic = int(round(float(base_val)))
    gross = basic
    deductions = int(round(gross * 0.10)) if gross > 0 else 0
    net = max(0, gross - deductions)
    month_str = payload.month.strip()

    res = db.execute(
        text(
            """
            INSERT INTO payroll_slips
                (employee_id, month, basic_salary, gross_salary, deductions, net_salary, status)
            VALUES
                (:emp_id, :month, :basic_salary, :gross_salary, :deductions, :net_salary, 'paid')
            """
        ),
        {
            "emp_id": payload.employee_id,
            "month": month_str,
            "basic_salary": basic,
            "gross_salary": gross,
            "deductions": deductions,
            "net_salary": net,
        },
    )
    db.commit()
    slip_id = int(res.lastrowid)

    return {
        "id": slip_id,
        "employee_id": int(payload.employee_id),
        "month": month_str,
        "basic_salary": basic,
        "gross_salary": gross,
        "deductions": deductions,
        "net_salary": net,
        "status": "paid",
    }


@router.get("/{employee_id}")
def get_employee_payroll(
    employee_id: int,
    db: Session = Depends(get_db),
    _: dict = Depends(get_current_user),
):
    ensure_payroll_table(db)
    rows = db.execute(
        text(
            """
            SELECT
                id,
                employee_id,
                month,
                basic_salary,
                gross_salary,
                deductions,
                net_salary,
                status
            FROM payroll_slips
            WHERE employee_id = :emp_id
            ORDER BY id DESC
            """
        ),
        {"emp_id": employee_id},
    ).mappings().all()

    return [
        {
            "id": int(r["id"]),
            "employee_id": int(r["employee_id"]),
            "month": r["month"],
            "basic_salary": int(r["basic_salary"] or 0),
            "gross_salary": int(r["gross_salary"] or 0),
            "deductions": int(r["deductions"] or 0),
            "net_salary": int(r["net_salary"] or 0),
            "status": r["status"] or "paid",
        }
        for r in rows
    ]