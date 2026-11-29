import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routers import attendance, auth, employees, leaves, payroll

app = FastAPI(title="HRMS Portal API")

allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "*").strip()
allow_origins = (
    ["*"]
    if allowed_origins_env == "*"
    else [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(employees.router)
app.include_router(attendance.router)
app.include_router(leaves.router)
app.include_router(payroll.router)


@app.get("/")
def root():
    return {"status": "ok", "service": "HRMS Portal API"}