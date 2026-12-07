
from pydantic import BaseModel, ConfigDict, Field


class RiderComplaintReviewRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    status: str | None = None
    resolution_action: str | None = Field(
        default=None,
        alias="resolutionAction",
        max_length=255,
    )
    reason: str = ""
    history_only: bool = Field(
        default=False,
        alias="historyOnly",
    )
    previous_rider_status: str | None = Field(
        default=None,
        alias="previousRiderStatus",
        max_length=30,
    )
    new_rider_status: str | None = Field(
        default=None,
        alias="newRiderStatus",
        max_length=30,
    )
