from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database.connection import get_db
from routers.auth import get_current_user, require_admin
from schemas.employee import EmployeeCreate, EmployeeOut, EmployeeUpdate
from utils.hashing import hash_password

router = APIRouter(prefix="/api/employees", tags=["Employees"])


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
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()


def _sync_credentials_log(
    db: Session,
    emp_id: int,
    name: str,
    email: str,
    department: str,
    role: str,
    plain_password: Optional[str] = None,
) -> None:
    ensure_credentials_log_table(db)
    existing = db.execute(
        text(
            "SELECT employee_id, access_password FROM employee_credentials_log WHERE employee_id = :emp_id"
        ),
        {"emp_id": emp_id},
    ).mappings().first()

    if existing:
        next_pw = (
            plain_password
            if (plain_password is not None and plain_password.strip())
            else existing["access_password"]
        )
        db.execute(
            text(
                """
                UPDATE employee_credentials_log
                SET name = :name,
                    email = :email,
                    department = :department,
                    role = :role,
                    access_password = :access_password
                WHERE employee_id = :emp_id
                """
            ),
            {
                "emp_id": emp_id,
                "name": name,
                "email": email,
                "department": department,
                "role": role,
                "access_password": next_pw,
            },
        )
    else:
        fallback_pw = (
            plain_password.strip()
            if (plain_password is not None and plain_password.strip())
            else (f"Admin@{emp_id}23" if role == "admin" else f"Emp@{emp_id}23")
        )
        db.execute(
            text(
                """
                INSERT INTO employee_credentials_log
                    (employee_id, name, email, department, role, access_password)
                VALUES
                    (:emp_id, :name, :email, :department, :role, :access_password)
                """
            ),
            {
                "emp_id": emp_id,
                "name": name,
                "email": email,
                "department": department,
                "role": role,
                "access_password": fallback_pw,
            },
        )


@router.get("/", response_model=List[EmployeeOut])
def list_employees(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    rows = db.execute(
        text(
            """
            SELECT id, name, email, department, role, salary
            FROM employees
            ORDER BY id ASC
            """
        )
    ).mappings().all()

    return [
        {
            "id": r["id"],
            "name": r["name"],
            "email": r["email"],
            "department": r["department"] or "General",
            "role": str(r["role"] or "employee").lower(),
            "salary": int(r["salary"] or 0),
        }
        for r in rows
    ]


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    row = db.execute(
        text(
            """
            SELECT id, name, email, department, role, salary
            FROM employees
            WHERE id = :emp_id
            """
        ),
        {"emp_id": employee_id},
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee #{employee_id} not found.",
        )

    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "department": row["department"] or "General",
        "role": str(row["role"] or "employee").lower(),
        "salary": int(row["salary"] or 0),
    }


@router.post("/", response_model=EmployeeOut, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
):
    clean_name = payload.name.strip()
    clean_email = payload.email.strip().lower()
    clean_dept = payload.department.strip() or "General"
    clean_role = payload.role.lower()
    hashed_pw = hash_password(payload.password)

    try:
        result = db.execute(
            text(
                """
                INSERT INTO employees (name, email, department, role, password, salary)
                VALUES (:name, :email, :department, :role, :password, :salary)
                """
            ),
            {
                "name": clean_name,
                "email": clean_email,
                "department": clean_dept,
                "role": clean_role,
                "password": hashed_pw,
                "salary": int(payload.salary),
            },
        )
        new_id = int(result.lastrowid)
        _sync_credentials_log(
            db=db,
            emp_id=new_id,
            name=clean_name,
            email=clean_email,
            department=clean_dept,
            role=clean_role,
            plain_password=payload.password,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An employee with this email already exists.",
        )

    return get_employee(new_id, db=db)


@router.put("/{employee_id}", response_model=EmployeeOut)
def update_employee(
    employee_id: int,
    payload: EmployeeUpdate,
    db: Session = Depends(get_db),
    _: dict = Depends(require_admin),
):
    current = db.execute(
        text(
            "SELECT id, name, email, department, role, salary FROM employees WHERE id = :emp_id"
        ),
        {"emp_id": employee_id},
    ).mappings().first()
    if not current:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Employee #{employee_id} not found.",
        )

    updates = []
    params = {"emp_id": employee_id}

    next_name = payload.name.strip() if payload.name is not None else current["name"]
    next_email = (
        payload.email.strip().lower() if payload.email is not None else current["email"]
    )
    next_dept = (
        payload.department.strip()
        if payload.department is not None
        else (current["department"] or "General")
    )
    next_role = (
        payload.role.lower()
        if payload.role is not None
        else str(current["role"] or "employee").lower()
    )
    next_salary = (
        int(payload.salary) if payload.salary is not None else int(current["salary"] or 0)
    )
    has_new_pw = payload.password is not None and payload.password.strip() != ""

    if payload.name is not None:
        updates.append("name = :name")
        params["name"] = next_name
    if payload.email is not None:
        updates.append("email = :email")
        params["email"] = next_email
    if payload.department is not None:
        updates.append("department = :department")
        params["department"] = next_dept
    if payload.role is not None:
        updates.append("role = :role")
        params["role"] = next_role
    if has_new_pw:
        updates.append("password = :password")
        params["password"] = hash_password(payload.password)
    if payload.salary is not None:
        updates.append("salary = :salary")
        params["salary"] = next_salary

    try:
        if updates:
            db.execute(
                text(f"UPDATE employees SET {', '.join(updates)} WHERE id = :emp_id"),
                params,
            )
        _sync_credentials_log(
            db=db,
            emp_id=employee_id,
            name=next_name,
            email=next_email,
            department=next_dept,
            role=next_role,
            plain_password=payload.password if has_new_pw else None,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already in use by another employee.",
        )

    return get_employee(employee_id, db=db)