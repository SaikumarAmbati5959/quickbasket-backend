from pydantic import BaseModel, EmailStr, Field


class AdminRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class AdminRegisterResponse(BaseModel):
    message: str
    user_id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool