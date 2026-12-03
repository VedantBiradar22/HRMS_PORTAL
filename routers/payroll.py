from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/payroll", tags=["Payroll"])


class PayslipGenerateRequest(BaseModel):
    employee_id: int
    month: Optional[str] = Field(default=None, max_length=20)
    pay_month: Optional[str] = Field(default=None, max_length=20)
    basic_salary: Optional[int] = Field(default=None, ge=0)
    allowances: int = Field(default=0, ge=0)
    deductions: Optional[int] = Field(default=None, ge=0)
    status: str = Field(default="paid", max_length=20)


def ensure_payroll_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS payroll_slips (
                id SERIAL PRIMARY KEY,
                employee_id INT NOT NULL,
                month VARCHAR(20) NOT NULL,
                basic_salary INT NOT NULL DEFAULT 0,
                gross_salary INT NOT NULL DEFAULT 0,
                deductions INT NOT NULL DEFAULT 0,
                net_salary INT NOT NULL DEFAULT 0,
                status VARCHAR(20) NOT NULL DEFAULT 'paid',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.execute(
        text("CREATE INDEX IF NOT EXISTS idx_payroll_emp ON payroll_slips (employee_id)")
    )
    db.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_payroll_slips_emp_month ON payroll_slips (employee_id, month)"
        )
    )
    db.commit()


def _serialize_slip(row) -> dict:
    m = dict(row._mapping)
    return {
        "id": m["id"],
        "employee_id": m["employee_id"],
        "employee_name": m.get("employee_name"),
        "employee_email": m.get("employee_email"),
        "department": m.get("department"),
        "role": m.get("role"),
        "month": m["month"],
        "basic_salary": m["basic_salary"],
        "gross_salary": m["gross_salary"],
        "deductions": m["deductions"],
        "net_salary": m["net_salary"],
        "status": m["status"],
        "created_at": str(m["created_at"]) if m.get("created_at") else None,
    }


@router.get("/")
def list_payroll_slips(
    employee_id: Optional[int] = Query(default=None),
    month: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_payroll_table(db)

    query = """
        SELECT
            p.id,
            p.employee_id,
            e.full_name AS employee_name,
            e.email AS employee_email,
            e.department AS department,
            e.role AS role,
            p.month,
            p.basic_salary,
            p.gross_salary,
            p.deductions,
            p.net_salary,
            p.status,
            p.created_at
        FROM payroll_slips p
        LEFT JOIN employees e ON e.id = p.employee_id
        WHERE 1=1
    """
    params = {}

    if employee_id is not None:
        query += " AND p.employee_id = :employee_id"
        params["employee_id"] = employee_id

    if month and month.strip():
        query += " AND LOWER(p.month) = LOWER(:month)"
        params["month"] = month.strip()

    query += " ORDER BY p.id DESC"
    rows = db.execute(text(query), params).fetchall()
    return [_serialize_slip(r) for r in rows]


@router.get("/{employee_id}")
def get_employee_payroll(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_payroll_table(db)

    rows = db.execute(
        text(
            """
            SELECT
                p.id,
                p.employee_id,
                e.full_name AS employee_name,
                e.email AS employee_email,
                e.department AS department,
                e.role AS role,
                p.month,
                p.basic_salary,
                p.gross_salary,
                p.deductions,
                p.net_salary,
                p.status,
                p.created_at
            FROM payroll_slips p
            LEFT JOIN employees e ON e.id = p.employee_id
            WHERE p.employee_id = :employee_id
            ORDER BY p.id DESC
            """
        ),
        {"employee_id": employee_id},
    ).fetchall()
    return [_serialize_slip(r) for r in rows]


@router.post("/generate", status_code=201)
@router.post("/", status_code=201)
def generate_payslip(
    payload: PayslipGenerateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_payroll_table(db)

    emp = db.execute(
        text("SELECT id, full_name AS name, email, department, role, salary FROM employees WHERE id = :emp_id"),
        {"emp_id": payload.employee_id},
    ).fetchone()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    emp_map = dict(emp._mapping)
    target_month = (payload.month or payload.pay_month or "").strip() or datetime.now().strftime("%B %Y")
    base_sal = (
        payload.basic_salary
        if payload.basic_salary is not None
        else int(emp_map.get("salary") or 50000)
    )
    allowances = int(payload.allowances or 0)
    gross_sal = base_sal + allowances
    deductions = (
        int(payload.deductions)
        if payload.deductions is not None
        else int(round(gross_sal * 0.10))
    )
    net_sal = max(gross_sal - deductions, 0)
    slip_status = (payload.status or "paid").strip().lower() or "paid"

    row = db.execute(
        text(
            """
            INSERT INTO payroll_slips
                (employee_id, month, basic_salary, gross_salary, deductions, net_salary, status)
            VALUES
                (:employee_id, :month, :basic_salary, :gross_salary, :deductions, :net_salary, :status)
            ON CONFLICT (employee_id, month) DO UPDATE SET
                basic_salary = EXCLUDED.basic_salary,
                gross_salary = EXCLUDED.gross_salary,
                deductions = EXCLUDED.deductions,
                net_salary = EXCLUDED.net_salary,
                status = EXCLUDED.status
            RETURNING id, employee_id, month, basic_salary, gross_salary, deductions, net_salary, status, created_at
            """
        ),
        {
            "employee_id": payload.employee_id,
            "month": target_month,
            "basic_salary": base_sal,
            "gross_salary": gross_sal,
            "deductions": deductions,
            "net_salary": net_sal,
            "status": slip_status,
        },
    ).fetchone()
    db.commit()

    data = dict(row._mapping)
    data["employee_name"] = emp_map["name"]
    data["employee_email"] = emp_map["email"]
    data["department"] = emp_map["department"]
    data["role"] = emp_map["role"]
    return _serialize_slip(type("RowObj", (), {"_mapping": data})())