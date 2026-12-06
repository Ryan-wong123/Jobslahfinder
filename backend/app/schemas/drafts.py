"""Draft schemas (data-model.md ``drafts``): the question is plain text, both texts are bounded to 8,000."""
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, model_validator

from app.models.enums import DraftKind
from app.services.ai_gateway import AI_DISCLAIMER

MAX_DRAFT_CHARS = 8000
MAX_PROMPT_LABEL_CHARS = 300


class Tone(StrEnum):
    FORMAL = "FORMAL"
    FRIENDLY = "FRIENDLY"
    CONCISE = "CONCISE"


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


PromptLabel = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_PROMPT_LABEL_CHARS), AfterValidator(_no_nul)
]
DraftText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_DRAFT_CHARS), AfterValidator(_no_nul)
]


class DraftCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: DraftKind
    prompt_label: PromptLabel | None = None
    tone: Tone | None = None

    @model_validator(mode="after")
    def _label_matches_kind(self) -> "DraftCreate":
        if self.kind == DraftKind.SHORT_ANSWER and self.prompt_label is None:
            raise ValueError("A short answer needs the question")
        if self.kind == DraftKind.COVER_LETTER and self.prompt_label is not None:
            raise ValueError("A cover letter has no question")
        return self


class DraftUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edited_text: DraftText  # generated_text is not an accepted field: the original is never overwritten


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    kind: DraftKind
    prompt_label: str | None
    generated_text: str
    edited_text: str | None
    created_at: datetime
    updated_at: datetime
    is_suggestion: bool = True  # FR-010: every draft carries the label
    disclaimer: str = AI_DISCLAIMER
