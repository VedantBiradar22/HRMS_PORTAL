from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas.employee import EmployeeCreate, EmployeeUpdate
from database.connection import get_db
from utils.hashing import hash_password

router = APIRouter(prefix="/api/employees", tags=["Employees"])


@router.post("/")
def create_employee(employee: EmployeeCreate, db: Session = Depends(get_db)):
    hashed_pw = hash_password(employee.password)
    sql = text("""
        INSERT INTO employees (name, email, department, role, password, salary)
        VALUES (:name, :email, :department, :role, :password, :salary)
    """)
    db.execute(sql, {
        "name": employee.name,
        "email": employee.email,
        "department": employee.department,
        "role": employee.role,
        "password": hashed_pw,
        "salary": employee.salary
    })
    db.commit()
    return {"message": "Employee created successfully"}


@router.put("/{employee_id}")
def update_employee(employee_id: int, payload: EmployeeUpdate, db: Session = Depends(get_db)):
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    set_clauses = [f"{field} = :{field}" for field in updates]
    params = {**updates, "emp_id": employee_id}

    sql = text(f"""
        UPDATE employees
        SET {", ".join(set_clauses)}
        WHERE id = :emp_id
    """)
    result = db.execute(sql, params)
    db.commit()

    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Employee not found")

    return {"message": f"Employee {employee_id} updated successfully"}

@router.get("/")
def list_employees(db: Session = Depends(get_db)):
    sql = text("""
        SELECT id, name, email, department, role, salary
        FROM employees
        ORDER BY id ASC
    """)
    return db.execute(sql).mappings().all()


@router.get("/{employee_id}")
def get_employee(employee_id: int, db: Session = Depends(get_db)):
    sql = text("""
        SELECT id, name, email, department, role, salary
        FROM employees
        WHERE id = :emp_id
    """)
    row = db.execute(sql, {"emp_id": employee_id}).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Employee not found")
    return row