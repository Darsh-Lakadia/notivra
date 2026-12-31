import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, func
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.core.ids import new_id

MAX_DISPLAY_NAME = 100


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            f"char_length(display_name) BETWEEN 1 AND {MAX_DISPLAY_NAME}", name="display_name"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    email_verified_at: Mapped[datetime | None]
    password_hash: Mapped[str]
    display_name: Mapped[str]
    # The picture is in the bucket under this ID. A new picture gets a new one.
    avatar_id: Mapped[uuid.UUID | None]
    # NULL means: whatever the browser uses.
    locale: Mapped[str | None]
    timezone: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
