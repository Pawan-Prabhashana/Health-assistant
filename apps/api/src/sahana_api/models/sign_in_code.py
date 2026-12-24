"""Pending sign-in codes, at most one per phone number."""

from __future__ import annotations

import datetime

from sqlalchemy import Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from sahana_api.models.base import Base
from sahana_api.models.datetime import utc_timestamptz


class SignInCode(Base):
    """A salted hash of a one-time code, with its expiry and guess count."""

    __tablename__ = "sign_in_codes"

    phone: Mapped[str] = mapped_column(Text, primary_key=True)
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    salt: Mapped[str] = mapped_column(Text, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    expires_at: Mapped[datetime.datetime] = utc_timestamptz(nullable=False)
