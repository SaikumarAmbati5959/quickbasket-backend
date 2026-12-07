
from pydantic import BaseModel, Field


class RiderStatusUpdate(BaseModel):
    status: str
    reason: str | None = Field(default=None, max_length=500)
