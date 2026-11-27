import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from routers import auth, employees

app = FastAPI(
    title="HRMS API",
    version="2.0.0",
    description="Human Resource Management System backend with FastAPI and MySQL.",
)

allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]
extra_origins = os.getenv("CORS_ORIGINS", "")
if extra_origins:
    allowed_origins.extend([o.strip() for o in extra_origins.split(",") if o.strip()])

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(employees.router)

# Include your existing routers if present in D:\HRMS_BACKEND\routers\
for optional_router in ("leaves", "attendance", "payroll", "announcements", "dashboard"):
    try:
        mod = __import__(f"routers.{optional_router}", fromlist=["router"])
        if hasattr(mod, "router"):
            app.include_router(mod.router)
    except ImportError:
        pass


@app.get("/")
def health_check():
    return {"status": "ok", "service": "HRMS FastAPI Backend"}