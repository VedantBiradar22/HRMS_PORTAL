import secrets
import string
from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user

router = APIRouter(prefix="/api/employees", tags=["Employees"])


class EmployeeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=100)
    department: str = Field(default="Engineering", max_length=100)
    role: str = Field(default="Developer", max_length=50)
    password: Optional[str] = Field(default=None, max_length=128)
    salary: int = Field(default=50000, ge=0)
    phone: Optional[str] = Field(default="", max_length=30)


class EmployeeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    email: Optional[str] = Field(default=None, min_length=3, max_length=100)
    department: Optional[str] = Field(default=None, max_length=100)
    role: Optional[str] = Field(default=None, max_length=50)
    password: Optional[str] = Field(default=None, max_length=128)
    salary: Optional[int] = Field(default=None, ge=0)
    phone: Optional[str] = Field(default=None, max_length=30)


def ensure_employees_columns(db: Session) -> None:
    db.execute(text("ALTER TABLE employees ADD COLUMN IF NOT EXISTS phone VARCHAR(30) DEFAULT ''"))
    db.commit()


def ensure_credentials_log_table(db: Session) -> None:
    db.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS employee_credentials_log (
                employee_id INT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) NOT NULL,
                department VARCHAR(100) NOT NULL,
                role VARCHAR(50) NOT NULL,
                access_password VARCHAR(100) NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()


def _sync_employees_sequence(db: Session) -> None:
    db.execute(
        text(
            """
            SELECT setval(
                pg_get_serial_sequence('employees', 'id'),
                COALESCE((SELECT MAX(id) FROM employees), 1),
                true
            )
            """
        )
    )
    db.commit()


def _hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _generate_random_password(length: int = 10) -> str:
    alphabet = string.ascii_letters + string.digits + "@#!"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _normalize_role(raw_role: Optional[str]) -> str:
    r = (raw_role or "Developer").strip()
    lower = r.lower()
    if "admin" in lower:
        return "admin"
    if lower == "hr" or "human resource" in lower:
        return "hr"
    if "developer" in lower:
        return "Developer"
    if "business analyst" in lower or lower == "ba":
        return "Business Analyst"
    if "sales" in lower:
        return "Sales"
    return r or "Developer"


def _sync_credentials_log(
    db: Session,
    employee_id: int,
    name: str,
    email: str,
    department: str,
    role: str,
    plain_password: Optional[str],
) -> None:
    if not plain_password:
        return
    ensure_credentials_log_table(db)
    db.execute(
        text(
            """
            INSERT INTO employee_credentials_log
                (employee_id, full_name, email, department, role, access_password, updated_at)
            VALUES
                (:employee_id, :name, :email, :department, :role, :access_password, CURRENT_TIMESTAMP)
            ON CONFLICT (employee_id) DO UPDATE SET
                full_name = EXCLUDED.full_name,
                email = EXCLUDED.email,
                department = EXCLUDED.department,
                role = EXCLUDED.role,
                access_password = EXCLUDED.access_password,
                updated_at = CURRENT_TIMESTAMP
            """
        ),
        {
            "employee_id": employee_id,
            "name": name,
            "email": email,
            "department": department,
            "role": role,
            "access_password": plain_password,
        },
    )
    db.commit()


def _serialize_employee(row) -> dict:
    m = dict(row._mapping)
    return {
        "id": m["id"],
        "name": m["name"],
        "email": m["email"],
        "department": m.get("department") or "Engineering",
        "role": m.get("role") or "Developer",
        "salary": m.get("salary") if m.get("salary") is not None else 50000,
        "phone": m.get("phone") or "",
        "created_at": str(m["created_at"]) if m.get("created_at") else None,
    }


@router.get("/")
def list_employees(
    search: Optional[str] = Query(default=None),
    department: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_employees_columns(db)

    query = """
        SELECT id, full_name AS name, email, department, role, salary, phone, created_at
        FROM employees
        WHERE 1=1
    """
    params = {}

    if department and department.strip().lower() not in ("", "all", "all teams"):
        query += " AND LOWER(department) = LOWER(:department)"
        params["department"] = department.strip()

    if role and role.strip().lower() not in ("", "all", "all roles"):
        query += " AND LOWER(role) = LOWER(:role)"
        params["role"] = role.strip()

    if search and search.strip():
        q = f"%{search.strip()}%"
        query += """
            AND (
                LOWER(full_name) LIKE LOWER(:q)
                OR LOWER(email) LIKE LOWER(:q)
                OR LOWER(department) LIKE LOWER(:q)
                OR LOWER(role) LIKE LOWER(:q)
                OR CAST(id AS TEXT) LIKE :q
            )
        """
        params["q"] = q

    query += " ORDER BY id ASC"
    rows = db.execute(text(query), params).fetchall()
    return [_serialize_employee(r) for r in rows]


@router.post("/", status_code=201)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_employees_columns(db)

    clean_name = payload.name.strip()
    clean_email = payload.email.strip().lower()
    clean_dept = (payload.department or "Engineering").strip()
    clean_role = _normalize_role(payload.role)
    plain_password = (payload.password or "").strip() or _generate_random_password()
    hashed_password = _hash_password(plain_password)
    clean_phone = (payload.phone or "").strip()

    existing = db.execute(
        text("SELECT id FROM employees WHERE LOWER(email) = LOWER(:email)"),
        {"email": clean_email},
    ).fetchone()
    if existing:
        raise HTTPException(status_code=400, detail="An employee with this email already exists.")

    insert_sql = text(
        """
        INSERT INTO employees (full_name, email, department, role, password, salary, phone)
        VALUES (:name, :email, :department, :role, :password, :salary, :phone)
        RETURNING id, full_name AS name, email, department, role, salary, phone, created_at
        """
    )
    insert_params = {
        "name": clean_name,
        "email": clean_email,
        "department": clean_dept,
        "role": clean_role,
        "password": hashed_password,
        "salary": payload.salary,
        "phone": clean_phone,
    }

    try:
        inserted = db.execute(insert_sql, insert_params).fetchone()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "employees_pkey" in str(exc) or "id_key" in str(exc):
            _sync_employees_sequence(db)
            inserted = db.execute(insert_sql, insert_params).fetchone()
            db.commit()
        else:
            raise HTTPException(status_code=400, detail="Could not create employee due to a conflict.")

    _sync_credentials_log(
        db=db,
        employee_id=inserted._mapping["id"],
        name=clean_name,
        email=clean_email,
        department=clean_dept,
        role=clean_role,
        plain_password=plain_password,
    )

    result = _serialize_employee(inserted)
    result["generated_password"] = plain_password
    return result


@router.put("/{employee_id}")
@router.patch("/{employee_id}")
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    ensure_employees_columns(db)

    current = db.execute(
        text("SELECT id, full_name AS name, email, department, role, salary, phone, created_at FROM employees WHERE id = :id"),
        {"id": employee_id},
    ).fetchone()
    if not current:
        raise HTTPException(status_code=404, detail="Employee not found.")

    cur = dict(current._mapping)
    new_name = payload.name.strip() if payload.name is not None else cur["name"]
    new_email = payload.email.strip().lower() if payload.email is not None else cur["email"]
    new_dept = payload.department.strip() if payload.department is not None else (cur.get("department") or "Engineering")
    new_role = _normalize_role(payload.role) if payload.role is not None else (cur.get("role") or "Developer")
    new_salary = payload.salary if payload.salary is not None else (cur.get("salary") if cur.get("salary") is not None else 50000)
    new_phone = payload.phone.strip() if payload.phone is not None else (cur.get("phone") or "")

    plain_password = (payload.password or "").strip() if payload.password is not None else None
    password_clause = ""
    params = {
        "id": employee_id,
        "name": new_name,
        "email": new_email,
        "department": new_dept,
        "role": new_role,
        "salary": new_salary,
        "phone": new_phone,
    }
    if plain_password:
        password_clause = ", password = :password"
        params["password"] = _hash_password(plain_password)

    try:
        updated = db.execute(
            text(
                f"""
                UPDATE employees
                SET full_name = :name,
                    email = :email,
                    department = :department,
                    role = :role,
                    salary = :salary,
                    phone = :phone
                    {password_clause}
                WHERE id = :id
                RETURNING id, full_name AS name, email, department, role, salary, phone, created_at
                """
            ),
            params,
        ).fetchone()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Email already in use by another employee.")

    if plain_password:
        _sync_credentials_log(
            db=db,
            employee_id=employee_id,
            name=new_name,
            email=new_email,
            department=new_dept,
            role=new_role,
            plain_password=plain_password,
        )

    return _serialize_employee(updated)


@router.delete("/{employee_id}")
def delete_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    deleted = db.execute(
        text("DELETE FROM employees WHERE id = :id RETURNING id"),
        {"id": employee_id},
    ).fetchone()
    if not deleted:
        raise HTTPException(status_code=404, detail="Employee not found.")
    db.execute(text("DELETE FROM employee_credentials_log WHERE employee_id = :id"), {"id": employee_id})
    db.commit()
    return {"deleted": True, "id": employee_id}