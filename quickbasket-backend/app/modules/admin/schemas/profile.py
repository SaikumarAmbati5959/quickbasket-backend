
from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    AliasGenerator,
    model_validator,
)


def to_camel(string: str) -> str:
    parts = string.split("_")
    return parts[0] + "".join(
        word.capitalize() for word in parts[1:]
    )


class ProfileBase(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


# Retrieve admin profile
class AdminProfileResponse(ProfileBase):
    user_id: int
    name: str
    email: EmailStr
    phone: str | None = None
    avatar_url: str | None = None
    role: str
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime


# Partial profile update
class AdminProfileUpdateRequest(ProfileBase):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    avatar_url: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_not_empty(self):
        if not self.model_fields_set:
            raise ValueError("At least one profile field must be provided")

        if self.name is not None and not self.name.strip():
            raise ValueError("Name cannot be empty")

        return self


# Full profile update
class AdminProfileReplaceRequest(ProfileBase):
    name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    avatar_url: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_name(self):
        if not self.name.strip():
            raise ValueError("Name cannot be empty")
        return self


# Request email change
class AdminEmailChangeRequest(ProfileBase):
    new_email: EmailStr


# Email change response
class AdminEmailChangeResponse(ProfileBase):
    message: str


# Active session response
class AdminSessionResponse(ProfileBase):
    session_id: int
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime
    expires_at: datetime


# Session revocation response
class AdminSessionRevokeResponse(ProfileBase):
    message: str
class AdminEmailVerifyRequest(ProfileBase):
    token: str = Field(min_length=1)