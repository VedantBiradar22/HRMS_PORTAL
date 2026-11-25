from pydantic import BaseModel
from typing import Literal

class LeaveStatusUpdate(BaseModel):
    status: Literal["Approved", "Rejected"]