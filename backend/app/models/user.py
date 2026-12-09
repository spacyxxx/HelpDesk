from enum import StrEnum

from sqlalchemy import Enum as SQLEnum
from sqlalchemy import Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from ..database.base import Base


class UserRole(StrEnum):
    ADMIN = "admin"
    TECHNICIAN = "technician"
    EMPLOYEE = "employee"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[UserRole] = mapped_column(
        SQLEnum(
            UserRole,
            values_callable=lambda roles: [role.value for role in roles],
            native_enum=False,
            create_constraint=True,
            name="ck_users_role",
        )
    )

    __table_args__ = (
        Index("uq_users_email_lower", func.lower(email), unique=True),
    )
