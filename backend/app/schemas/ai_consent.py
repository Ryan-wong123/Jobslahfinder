from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class AiConsentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: StrictBool  # no coercion of "yes", 1 or "true" into consent
    notice_version: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9._-]+$")


class AiConsentStatus(BaseModel):
    consented: bool
    notice_version: str | None
    current_notice_version: str
    consented_at: datetime | None
    withdrawn_at: datetime | None
    notice_text: str
