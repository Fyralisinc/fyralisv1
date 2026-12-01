"""Typed private follow-up drafts; these records never issue company work."""

import json
from typing import Literal, Self

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class FollowUpForm(Contract):
    conditionId: str = Field(max_length=200)
    interventionIndex: int | None = Field(
        default=None, ge=0, exclude_if=lambda value: value is None
    )
    recipient: str = Field(max_length=2000)
    copiedRecipient: str = Field(max_length=2000)
    materialRequest: bool
    edits: dict[str, str]
    copies: dict[str, str]


class WritingRecovery(Contract):
    title: str = Field(max_length=500)
    content: str = Field(max_length=30000)
    goalId: str = Field(min_length=1, max_length=200)
    versionId: str | None = Field(
        default=None, max_length=200, exclude_if=lambda value: value is None
    )
    assessmentId: str | None = Field(
        default=None, max_length=200, exclude_if=lambda value: value is None
    )
    conditionId: str | None = Field(
        default=None, max_length=200, exclude_if=lambda value: value is None
    )
    interventionIndex: int | None = Field(
        default=None, ge=0, exclude_if=lambda value: value is None
    )
    resume: Literal["follow-up"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class PrivateGoalWriting(Contract):
    key: str = Field(min_length=1, max_length=700)
    goal_id: str = Field(min_length=1, max_length=200)
    revision: int = Field(ge=0)
    value: FollowUpForm | str | None
    recovery: WritingRecovery | None = None

    @model_validator(mode="after")
    def coherent(self) -> Self:
        if not self.key.startswith(("follow-up:", "recommendation:")):
            raise ValueError("Only follow-up writing can be saved here")
        if self.value is not None:
            if self.recovery is None or self.recovery.goalId != self.goal_id:
                raise ValueError("Writing needs its exact Goal scope")
            if self.key.startswith("follow-up:") != isinstance(self.value, FollowUpForm):
                raise ValueError("Writing form does not match its purpose")
        if len(json.dumps(self.model_dump(mode="json"), ensure_ascii=False)) > 60000:
            raise ValueError("Private writing is too long to save")
        return self


class PrivateWritingList(Contract):
    drafts: tuple[PrivateGoalWriting, ...]


class PrivateWritingReceipt(Contract):
    revision: int = Field(ge=1)
