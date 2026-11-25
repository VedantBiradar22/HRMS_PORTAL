from pydantic import BaseModel, Field

class PayrollGenerate(BaseModel):
    employee_id: int
    pay_month: str = Field(..., pattern=r"^\d{4}-\d{2}$", examples=["2026-11"])
    free_monthly_leaves: int = 2