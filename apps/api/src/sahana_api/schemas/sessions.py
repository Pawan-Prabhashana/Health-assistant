"""Session request and response schemas."""

from __future__ import annotations

import datetime
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sahana_api.schemas.chat import ChatMessageResponse


class SessionCreate(BaseModel):
    """Body for ``POST /sessions``."""

    title: str | None = Field(
        default=None,
        max_length=200,
        description="Optional title. By default a thread is named after its first message.",
    )

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        return (value.strip() or None) if value is not None else None


class SessionResponse(BaseModel):
    """A conversation thread."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime.datetime
    updated_at: datetime.datetime


class SessionDetailResponse(SessionResponse):
    """A thread with optionally embedded messages (``?include=messages``)."""

    messages: list[ChatMessageResponse] | None = Field(
        default=None, description="Present only when requested; otherwise null."
    )
