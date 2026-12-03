"""Shared column helpers so every module uses the same conventions."""

from datetime import datetime

from sqlalchemy import BigInteger, Identity, func
from sqlalchemy.orm import Mapped, mapped_column


def pk() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(), primary_key=True)


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())
