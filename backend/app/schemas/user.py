from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, StringConstraints

from ..models import UserRole


class UserProfile(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    name: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        min_length=1, max_length=150
    )
    email: EmailStr = Field(max_length=254)
    role: UserRole


class UserCreate(UserProfile):
    password: SecretStr = Field(min_length=6, max_length=30)


class UserResponse(UserProfile):
    model_config = ConfigDict(from_attributes=True)

    id: int
