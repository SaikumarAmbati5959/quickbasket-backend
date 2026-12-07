
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    model_validator,
)


def to_camel(string: str) -> str:
    parts = string.split("_")
    return parts[0] + "".join(
        word.capitalize() for word in parts[1:]
    )


class PlatformSettingsBase(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )


# Partial update of standard platform settings
class PlatformSettingsPatchRequest(PlatformSettingsBase):
    platform_name: str | None = Field(
        default=None, min_length=1, max_length=100
    )
    support_email: EmailStr | None = None
    currency: str | None = Field(
        default=None, pattern=r"^[A-Z]{3}$"
    )
    merchant_applications_enabled: bool | None = None

    @model_validator(mode="after")
    def validate_request(self):
        if not self.model_fields_set:
            raise ValueError("At least one setting must be provided")

        if (
            self.platform_name is not None
            and not self.platform_name.strip()
        ):
            raise ValueError("Platform name cannot be empty")

        return self


# Update an individual setting
class PlatformSettingUpdateRequest(PlatformSettingsBase):
    setting_value: Any
    description: str | None = Field(
        default=None, max_length=255
    )


# Full update of general platform settings
class GeneralSettingsUpdateRequest(PlatformSettingsBase):
    platform_name: str = Field(
        min_length=1, max_length=100
    )
    support_email: EmailStr | None
    currency: str = Field(
        pattern=r"^[A-Z]{3}$"
    )
    merchant_applications_enabled: bool

    @model_validator(mode="after")
    def validate_platform_name(self):
        if not self.platform_name.strip():
            raise ValueError("Platform name cannot be empty")
        return self


# Individual setting response
class PlatformSettingResponse(PlatformSettingsBase):
    setting_id: int
    setting_key: str
    setting_value: Any
    description: str | None = None
    updated_by: int | None = None
    updated_at: Any
