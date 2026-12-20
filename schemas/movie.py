from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MovieGenre(str, Enum):
    ACTION = "боевик"
    COMEDY = "комедия"
    DRAMA = "драма"
    FANTASY = "фэнтези"
    HORROR = "ужасы"
    THRILLER = "триллер"


class MovieCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    director: str = Field(min_length=1, max_length=150)
    year: int = Field(ge=1888, le=2100)
    genre: MovieGenre
    rating: float = Field(ge=0, le=10)


class MovieRead(MovieCreate):
    id: int


class MovieUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    director: str | None = Field(default=None, min_length=1, max_length=150)
    year: int | None = Field(default=None, ge=1888, le=2100)
    genre: MovieGenre | None = None
    rating: float | None = Field(default=None, ge=0, le=10)

    @model_validator(mode="before")
    @classmethod
    def reject_null_values(cls, values):
        if isinstance(values, dict) and any(value is None for value in values.values()):
            raise ValueError("Поля фильма нельзя обновлять значением null")
        return values
