
from datetime import datetime

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    ConfigDict,
    field_validator,
)


class UserCreate(BaseModel):
    """Схема регистрации нового пользователя."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    full_name: str = Field(
        min_length=2,
        max_length=255,
        description="Имя и фамилия пользователя",
    )

    password: str = Field(
        min_length=8,
        max_length=128,
        description="Пароль пользователя",
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        value = " ".join(value.split())

        if len(value) < 2:
            raise ValueError("Имя должно содержать минимум 2 символа")

        return value


class UserRead(BaseModel):
    """Схема публичной информации о пользователе."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class UserLogin(BaseModel):
    """Схема авторизации пользователя."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    password: str = Field(
        min_length=1,
        max_length=128,
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value


class UserUpdate(BaseModel):
    """Схема изменения пользовательского профиля."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=255,
    )

    email: EmailStr | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value):
        if value is None:
            return value

        value = " ".join(value.split())

        if len(value) < 2:
            raise ValueError("Имя должно содержать минимум 2 символа")

        return value


class UserPasswordChange(BaseModel):
    """Схема смены пароля."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(
        min_length=1,
        max_length=128,
    )

    new_password: str = Field(
        min_length=8,
        max_length=128,
    )


class Token(BaseModel):
    """Схема JWT-токена."""

    access_token: str
    token_type: str = "bearer"
    user: UserRead
