"""Interview preparation schemas (data-model.md ``interview_preps`` and ``practice_answers``)."""
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from app.services.ai_gateway import AI_DISCLAIMER

MAX_QUESTIONS = 10
MAX_QUESTION_CHARS = 300
MAX_NOTES_CHARS = 4000
MAX_ANSWER_CHARS = 4000
MAX_FEEDBACK_CHARS = 4000


def _no_nul(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Invalid characters")
    return value


AnswerText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ANSWER_CHARS), AfterValidator(_no_nul)
]


class PracticeAnswerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: Annotated[StrictInt, Field(ge=1, le=MAX_QUESTIONS)]
    answer_text: AnswerText  # feedback_text is not an accepted field; feedback comes only from the AI step


class QuestionOut(BaseModel):
    id: int
    text: str


class PracticeAnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question_id: int
    answer_text: str
    feedback_text: str | None
    created_at: datetime
    is_suggestion: bool = True
    disclaimer: str = AI_DISCLAIMER


class InterviewPrepOut(BaseModel):
    id: int
    application_id: int
    questions: list[QuestionOut] = Field(max_length=MAX_QUESTIONS)
    negotiation_notes: str | None
    practice_answers: list[PracticeAnswerOut]
    created_at: datetime
    updated_at: datetime
    is_suggestion: bool = True
    disclaimer: str = AI_DISCLAIMER
