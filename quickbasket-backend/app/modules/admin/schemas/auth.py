
from pydantic import BaseModel, EmailStr, Field, ConfigDict


# Login
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class AdminLoginInfo(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str


class LoginResponse(BaseModel):
    # Keep the existing snake_case fields for current API consumers.
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_in: int
    user_id: int
    email: EmailStr
    role: str

    # Add the camelCase/nested fields expected by the new Admin frontend.
    accessToken: str
    refreshToken: str
    admin: AdminLoginInfo
    
# Refresh token
class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_in: int


# Logout
class LogoutResponse(BaseModel):
    message: str


# Change password
class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=12, max_length=128)


# Forgot password
class ForgotPasswordRequest(BaseModel):
    email: EmailStr


# Reset password
class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1)
    new_password: str = Field(min_length=12, max_length=128)


# Password API response
class PasswordMessageResponse(BaseModel):
    message: str
