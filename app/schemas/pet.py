from datetime import date, datetime
from typing import Literal, Self
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.schemas.common import ORMModel

class PetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    species: Literal["dog", "cat", "bird", "rabbit", "other"]
    gender: Literal["male", "female"]
    breed: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    weight_kg: float | None = Field(default=None, gt=0, lt=200)
    photo_url: str | None = Field(default=None, max_length=500)
    notes: str | None = None
    @model_validator(mode="after")
    def birth_in_past(self) -> Self:
        if self.birth_date and self.birth_date >= date.today():
            raise ValueError("birth_date must be in the past")
        return self

class PetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    species: Literal["dog", "cat", "bird", "rabbit", "other"] | None = None
    gender: Literal["male", "female"] | None = None
    breed: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    weight_kg: float | None = Field(default=None, gt=0, lt=200)
    photo_url: str | None = Field(default=None, max_length=500)
    notes: str | None = None

    @model_validator(mode="after")
    def birth_in_past(self) -> Self:
        if self.birth_date and self.birth_date >= date.today():
            raise ValueError("birth_date must be in the past")
        return self

    @field_validator("name", "species", "gender", mode="before")
    @classmethod
    def required_values_cannot_be_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("provided fields cannot be null")
        return value

class PetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    species: str
    breed: str | None
    birth_date: date | None
    gender: str
    weight_kg: float | None
    photo_url: str | None
    notes: str | None
    is_deleted: bool = False


class PetList(BaseModel):
    items: list[PetOut]
