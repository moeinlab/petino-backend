from typing import Literal, Self
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator
from app.schemas.common import ORMModel

Role = Literal["pet_owner", "center_admin", "system_admin"]
CenterType = Literal["vet", "grooming", "boarding", "daycare"]

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr
    password: str = Field(min_length=8)
    role: Literal["pet_owner", "center_admin"]
    center_type: CenterType | None = None

    @model_validator(mode="after")
    def check_center_type(self) -> Self:
        if self.role == "center_admin" and self.center_type is None:
            raise ValueError("center_type is required for center_admin")
        if self.role == "pet_owner" and self.center_type is not None:
            raise ValueError("center_type must be null for pet_owner")
        return self

class LoginIn(BaseModel):
    identifier: str
    password: str

class RefreshIn(BaseModel):
    refresh_token: str

class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8)

class UserOut(ORMModel):
    id: int
    full_name: str
    username: str
    email: EmailStr
    role: Role
    center_type: CenterType | None
    phone: str | None = None
    photo_url: str | None = None

class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut

class RefreshOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"

class ProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    username: str | None = Field(default=None, min_length=3, max_length=30, pattern=r"^[a-zA-Z0-9_]+$")
    email: EmailStr | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("full_name", "username", "email", mode="before")
    @classmethod
    def supplied_values_cannot_be_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("provided fields cannot be null")
        return value
