from pydantic import BaseModel
from datetime import date

class AttendanceCreate(BaseModel):
    employee_id: int
    record_date: date
    status: str  # Example: "Present", "Absent", "Half-Day"