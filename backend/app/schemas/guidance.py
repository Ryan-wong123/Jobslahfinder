"""Guidance schemas (data-model.md ``guidance_items``) with the approved-host allowlist from plan.md "Approved Guide
Link Hosts" (FR-036). Links are stored as inert text; the platform never fetches them."""
import re
from datetime import date, datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

APPROVED_HOSTS = frozenset(
    {
        "mom.gov.sg", "www.mom.gov.sg", "stats.mom.gov.sg", "cpf.gov.sg", "www.cpf.gov.sg", "iras.gov.sg",
        "www.iras.gov.sg", "swda.gov.sg", "www.swda.gov.sg", "workforcesingapore.gov.sg", "www.wsg.gov.sg",
        "skillsfuture.gov.sg", "www.skillsfuture.gov.sg", "singstat.gov.sg", "www.singstat.gov.sg", "tal.sg",
        "www.tal.sg",
        # Added 2026-12-18 (owner decision, plan "Approved Guide Link Hosts"): e2i and the government mid-career summary; the two
        # mycareersfuture hosts carry the official Jobseeker Support scheme site and activity list (pending owner confirmation).
        "e2i.com.sg", "www.e2i.com.sg", "togetherforbetter.gov.sg", "www.togetherforbetter.gov.sg",
        "jobseekersupport.mycareersfuture.gov.sg", "static.mycareersfuture.gov.sg",
    }
)
DISCLAIMER = "General information only, not legal or financial advice. Check the official page for the current rules."
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SUMMARY_CHARS = 4000


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


def validate_official_url(value: str) -> str:
    """https only, exact host from the allowlist, no credentials, no port, no fragment; stored as inert text."""
    value = value.strip()
    if len(value) > 2048 or any(ord(ch) < 33 or ord(ch) == 127 for ch in value):
        raise ValueError("Invalid link")
    parts = urlsplit(value)
    if parts.scheme != "https" or parts.username or parts.password:
        raise ValueError("Invalid link")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError("Invalid link") from exc
    if port is not None or (parts.hostname or "") not in APPROVED_HOSTS or "@" in parts.netloc:
        raise ValueError("Invalid link")
    return parts._replace(fragment="").geturl()


Slug = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=SLUG_PATTERN)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160), AfterValidator(_no_nul)]
Summary = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SUMMARY_CHARS), AfterValidator(_no_nul)
]
OfficialUrl = Annotated[str, AfterValidator(validate_official_url)]


class GuidanceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: Slug
    title: Title
    summary: Summary
    official_url: OfficialUrl
    last_reviewed_on: date | None = None
    published: bool = False

    @model_validator(mode="after")
    def _publish_needs_review(self) -> "GuidanceCreate":
        if self.published and self.last_reviewed_on is None:
            raise ValueError("A topic needs a review date before it is published")
        return self


class GuidanceUpdate(BaseModel):
    """Only the fields sent change. The slug is permanent so links keep working."""

    model_config = ConfigDict(extra="forbid")

    title: Title | None = None
    summary: Summary | None = None
    official_url: OfficialUrl | None = None
    last_reviewed_on: date | None = None
    published: bool | None = None

    @model_validator(mode="after")
    def _required_not_null(self) -> "GuidanceUpdate":
        for name in ("title", "summary", "official_url", "published"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class GuidanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    title: str
    summary: str
    official_url: str
    last_reviewed_on: date
    disclaimer: str = Field(default=DISCLAIMER)

    @field_validator("disclaimer", mode="before")
    @classmethod
    def _fixed(cls, _value):
        return DISCLAIMER


class AdminGuidanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    kind: str
    title: str
    summary: str
    official_url: str
    last_reviewed_on: date | None
    published: bool
    next_review_due: date | None
    overdue: bool
    created_at: datetime
    updated_at: datetime
