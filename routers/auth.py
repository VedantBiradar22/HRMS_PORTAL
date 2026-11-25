from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from schemas.auth import LoginRequest
from database.connection import get_db
from utils.hashing import verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/login")
def login(credentials: LoginRequest, db: Session = Depends(get_db)):
    # 1. Search MySQL for an employee with this exact email
    sql = text("SELECT id, name, password, role FROM employees WHERE email = :email")
    user = db.execute(sql, {"email": str(credentials.email)}).mappings().first()
    
    # 2. If the email doesn't exist, reject them safely
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")
        
    # 3. Compare the typed password with the encrypted password from the database
    if not verify_password(credentials.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
        
    # 4. If they match, grant access!
    return {
        "message": "Login successful!",
        "user_data": {
            "id": user["id"],
            "name": user["name"],
            "role": user["role"]
        }
    }