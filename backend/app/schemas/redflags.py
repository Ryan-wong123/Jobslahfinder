"""Schemas for the posting warning-sign check (contracts/api.md "Red-flag check")."""
from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_TEXT = 20_000


class RedFlagRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if "\x00" in value or not value.strip():
            raise ValueError("Invalid text")
        return value
