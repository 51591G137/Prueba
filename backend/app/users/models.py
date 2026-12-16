"""User ORM model."""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import SoftDelete, Timestamps


class User(Base, Timestamps, SoftDelete):
    """Staff/user account authenticated by unique lowercase email."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(sa.Integer, primary_key=True)
    username: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    email: Mapped[str | None] = mapped_column(sa.String(254), unique=True, nullable=True)
    hashed_password: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True, server_default=sa.true())
    token_version: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0, server_default=sa.text("0"))
