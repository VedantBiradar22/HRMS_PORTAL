from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/payroll", tags=["Payroll"])


class PayrollCreateRequest(BaseModel):
    employee_id: int
    pay_period: str
    basic_pay: Optional[float] = None
    allowances: float = 0.0
    deductions: float = 0.0
    status: str = "pending"


class PayrollStatusUpdateRequest(BaseModel):
    status: str


def _ensure_payroll_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS payroll (
                id SERIAL PRIMARY KEY,
                employee_id INTEGER NOT NULL,
                employee_email VARCHAR(255) NOT NULL,
                pay_period VARCHAR(50) NOT NULL,
                basic_pay NUMERIC(12, 2) NOT NULL DEFAULT 0,
                allowances NUMERIC(12, 2) NOT NULL DEFAULT 0,
                deductions NUMERIC(12, 2) NOT NULL DEFAULT 0,
                net_pay NUMERIC(12, 2) NOT NULL DEFAULT 0,
                status VARCHAR(50) NOT NULL DEFAULT 'pending',
                created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()


def _to_float(val) -> float:
    if val is None:
        return 0.0
    if isinstance(val, Decimal):
        return float(val)
    return float(val)


def _serialize_payroll(row_map: dict) -> dict:
    created = row_map.get("created_at")
    basic = _to_float(row_map.get("basic_pay"))
    allow = _to_float(row_map.get("allowances"))
    deduct = _to_float(row_map.get("deductions"))
    net_raw = row_map.get("net_pay")
    net = _to_float(net_raw) if net_raw is not None else round(basic + allow - deduct, 2)

    return {
        "id": row_map.get("id"),
        "employee_id": row_map.get("employee_id"),
        "employee_name": row_map.get("employee_name"),
        "employee_email": row_map.get("employee_email"),
        "department": row_map.get("department"),
        "pay_period": row_map.get("pay_period"),
        "basic_pay": basic,
        "allowances": allow,
        "deductions": deduct,
        "net_pay": net,
        "status": row_map.get("status") or "pending",
        "created_at": str(created) if created is not None else None,
    }


@router.get("/")
def list_payroll(
    employee_id: Optional[int] = Query(default=None),
    pay_period: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_payroll_table(db)

    query = """
        SELECT
            p.id,
            p.employee_id,
            e.full_name AS employee_name,
            COALESCE(p.employee_email, e.email) AS employee_email,
            e.department AS department,
            p.pay_period,
            p.basic_pay,
            p.allowances,
            p.deductions,
            p.net_pay,
            p.status,
            p.created_at
        FROM payroll p
        LEFT JOIN employees e ON e.id = p.employee_id
        WHERE 1=1
    """
    params: dict = {}

    if employee_id is not None:
        query += " AND p.employee_id = :employee_id"
        params["employee_id"] = employee_id

    if pay_period is not None and pay_period.strip():
        query += " AND p.pay_period = :pay_period"
        params["pay_period"] = pay_period.strip()

    query += " ORDER BY p.id DESC"

    rows = db.execute(text(query), params).mappings().all()
    return [_serialize_payroll(dict(r)) for r in rows]


@router.get("/employee/{employee_id}")
def get_employee_payroll(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_payroll_table(db)

    rows = (
        db.execute(
            text(
                """
                SELECT
                    p.id,
                    p.employee_id,
                    e.full_name AS employee_name,
                    COALESCE(p.employee_email, e.email) AS employee_email,
                    e.department AS department,
                    p.pay_period,
                    p.basic_pay,
                    p.allowances,
                    p.deductions,
                    p.net_pay,
                    p.status,
                    p.created_at
                FROM payroll p
                LEFT JOIN employees e ON e.id = p.employee_id
                WHERE p.employee_id = :employee_id
                ORDER BY p.id DESC
                """
            ),
            {"employee_id": employee_id},
        )
        .mappings()
        .all()
    )
    return [_serialize_payroll(dict(r)) for r in rows]


@router.post("/")
def create_payroll(
    payload: PayrollCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_payroll_table(db)

    emp = (
        db.execute(
            text(
                """
                SELECT id, full_name, email, department, salary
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

    base_salary = (
        float(payload.basic_pay)
        if payload.basic_pay is not None
        else _to_float(emp.get("salary"))
    )
    allowances_val = float(payload.allowances or 0.0)
    deductions_val = float(payload.deductions or 0.0)
    net_val = round(base_salary + allowances_val - deductions_val, 2)
    clean_status = (payload.status or "pending").strip().lower()

    row = (
        db.execute(
            text(
                """
                INSERT INTO payroll (
                    employee_id,
                    employee_email,
                    pay_period,
                    basic_pay,
                    allowances,
                    deductions,
                    net_pay,
                    status
                )
                VALUES (
                    :employee_id,
                    :employee_email,
                    :pay_period,
                    :basic_pay,
                    :allowances,
                    :deductions,
                    :net_pay,
                    :status
                )
                RETURNING
                    id,
                    employee_id,
                    employee_email,
                    pay_period,
                    basic_pay,
                    allowances,
                    deductions,
                    net_pay,
                    status,
                    created_at
                """
            ),
            {
                "employee_id": payload.employee_id,
                "employee_email": emp["email"],
                "pay_period": payload.pay_period.strip(),
                "basic_pay": base_salary,
                "allowances": allowances_val,
                "deductions": deductions_val,
                "net_pay": net_val,
                "status": clean_status,
            },
        )
        .mappings()
        .first()
    )
    db.commit()

    data = dict(row)
    data["employee_name"] = emp["full_name"]
    data["department"] = emp["department"]
    return _serialize_payroll(data)


@router.post("/generate")
def generate_payslip(
    payload: PayrollCreateRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return create_payroll(payload=payload, db=db, current_user=current_user)


@router.put("/{payroll_id}/status")
@router.patch("/{payroll_id}/status")
@router.put("/{payroll_id}/pay")
@router.patch("/{payroll_id}/pay")
@router.post("/{payroll_id}/pay")
def update_payroll_status(
    payroll_id: int,
    payload: Optional[PayrollStatusUpdateRequest] = None,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    _ensure_payroll_table(db)

    next_status = (payload.status if payload and payload.status else "paid").strip().lower()
    updated = (
        db.execute(
            text(
                """
                UPDATE payroll
                SET status = :status
                WHERE id = :payroll_id
                RETURNING
                    id,
                    employee_id,
                    employee_email,
                    pay_period,
                    basic_pay,
                    allowances,
                    deductions,
                    net_pay,
                    status,
                    created_at
                """
            ),
            {"status": next_status, "payroll_id": payroll_id},
        )
        .mappings()
        .first()
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Payroll record not found")

    db.commit()

    emp = (
        db.execute(
            text("SELECT full_name, department FROM employees WHERE id = :emp_id"),
            {"emp_id": updated["employee_id"]},
        )
        .mappings()
        .first()
    )

    data = dict(updated)
    if emp:
        data["employee_name"] = emp["full_name"]
        data["department"] = emp["department"]
    return _serialize_payroll(data)


@router.get("/{employee_id}")
def get_payroll_by_employee_path(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    return get_employee_payroll(employee_id=employee_id, db=db, current_user=current_user)