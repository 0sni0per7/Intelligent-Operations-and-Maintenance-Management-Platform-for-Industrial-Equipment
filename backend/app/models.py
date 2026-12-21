import uuid
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import EmailStr, field_validator, model_validator
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy import CheckConstraint, String
from sqlmodel import Field, Relationship, SQLModel
from sqlmodel._compat import SQLModelConfig


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def normalize_device_code(value: str) -> str:
    return value.strip()


def _validate_non_nullable_updates(
    model: SQLModel, field_names: tuple[str, ...]
) -> None:
    for field_name in field_names:
        if field_name in model.model_fields_set and getattr(model, field_name) is None:
            raise ValueError(f"{field_name} cannot be null")


# Shared properties
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    items: list[Item] = Relationship(back_populates="owner", cascade_delete=True)
    responsible_devices: list[Device] = Relationship(
        back_populates="responsible_user",
        passive_deletes=True,
    )


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    pass


# Properties to receive on item update
class ItemUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=255)


# Database model, database table inferred from class name
class Item(ItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(default_factory=get_datetime_utc)
    owner_id: uuid.UUID = Field(
        foreign_key="user.id", nullable=False, ondelete="CASCADE"
    )
    owner: User | None = Relationship(back_populates="items")


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    created_at: datetime | None = None


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


class DeviceStatus(StrEnum):
    in_service = "in_service"
    idle = "idle"
    maintenance = "maintenance"
    out_of_service = "out_of_service"
    retired = "retired"
    scrapped = "scrapped"


# Shared properties
class DeviceCategoryBase(SQLModel):
    name: str = Field(min_length=1, max_length=255, unique=True, index=True)
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class DeviceCategoryLink(SQLModel, table=True):
    __tablename__ = "device_category_link"

    device_id: uuid.UUID = Field(
        foreign_key="device.id",
        primary_key=True,
        ondelete="CASCADE",
    )
    category_id: uuid.UUID = Field(
        foreign_key="device_category.id",
        primary_key=True,
        ondelete="RESTRICT",
        index=True,
    )


# Database model
class DeviceCategory(DeviceCategoryBase, table=True):
    __tablename__ = "device_category"
    __table_args__ = (
        CheckConstraint(
            "btrim(name) <> ''",
            name="ck_device_category_name_nonblank",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(default_factory=get_datetime_utc, nullable=False)
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        nullable=False,
        sa_column_kwargs={"onupdate": get_datetime_utc},
    )
    devices: list[Device] = Relationship(
        back_populates="categories",
        link_model=DeviceCategoryLink,
        passive_deletes="all",
    )


# Properties to return via API
class DeviceCategoryPublic(DeviceCategoryBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class DeviceCategoriesPublic(SQLModel):
    data: list[DeviceCategoryPublic]
    count: int


class DeviceCategoryCreate(DeviceCategoryBase):
    pass


class DeviceCategoryUpdate(SQLModel):
    name: Annotated[str, Field(min_length=1, max_length=255)] | SkipJsonSchema[None] = (
        None
    )
    description: str | None = Field(default=None, max_length=255)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def validate_non_nullable_fields(self) -> Self:
        _validate_non_nullable_updates(self, ("name",))
        return self


# Shared properties
class DeviceBase(SQLModel):
    device_code: str = Field(
        min_length=1,
        max_length=64,
        unique=True,
        index=True,
        description=(
            "Device code. Leading and trailing whitespace is trimmed; "
            "matching and uniqueness are case-sensitive."
        ),
    )
    name: str = Field(min_length=1, max_length=255)
    model: str | None = Field(default=None, max_length=128)
    manufacturer: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    purchase_date: date | None = None
    commissioned_at: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("device_code", mode="before")
    @classmethod
    def normalize_device_code_field(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_device_code(value)
        return value

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


# Database model
class Device(DeviceBase, table=True):
    __tablename__ = "device"
    __table_args__ = (
        CheckConstraint(
            "status IN ("
            "'in_service', 'idle', 'maintenance', "
            "'out_of_service', 'retired', 'scrapped'"
            ")",
            name="ck_device_status",
        ),
        CheckConstraint(
            "btrim(device_code) <> ''",
            name="ck_device_code_nonblank",
        ),
        CheckConstraint(
            "btrim(name) <> ''",
            name="ck_device_name_nonblank",
        ),
    )

    status: DeviceStatus = Field(
        default=DeviceStatus.idle,
        sa_type=String(20),
        sa_column_kwargs={"server_default": "idle"},
        index=True,
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    version: int = Field(default=1, ge=1, sa_column_kwargs={"server_default": "1"})
    responsible_user_id: uuid.UUID | None = Field(
        default=None,
        foreign_key="user.id",
        nullable=True,
        ondelete="SET NULL",
        index=True,
    )
    created_at: datetime = Field(default_factory=get_datetime_utc, nullable=False)
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        nullable=False,
        sa_column_kwargs={"onupdate": get_datetime_utc},
    )
    responsible_user: User | None = Relationship(
        back_populates="responsible_devices",
    )
    categories: list[DeviceCategory] = Relationship(
        back_populates="devices",
        link_model=DeviceCategoryLink,
        passive_deletes="all",
    )


# Properties to receive via API
class DeviceCreate(DeviceBase):
    model_config = SQLModelConfig(extra="forbid")

    responsible_user_id: uuid.UUID | None = None
    category_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("category_ids")
    @classmethod
    def deduplicate_category_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        return list(dict.fromkeys(value))


class DeviceUpdate(SQLModel):
    model_config = SQLModelConfig(extra="forbid")

    device_code: (
        Annotated[str, Field(min_length=1, max_length=64)] | SkipJsonSchema[None]
    ) = None
    name: Annotated[str, Field(min_length=1, max_length=255)] | SkipJsonSchema[None] = (
        None
    )
    model: str | None = Field(default=None, max_length=128)
    manufacturer: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    purchase_date: date | None = None
    commissioned_at: date | None = None
    expected_version: int = Field(ge=1)
    responsible_user_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)
    category_ids: list[uuid.UUID] = Field(
        default_factory=list,
        description=(
            "Omit to preserve existing categories; an empty array clears all "
            "categories; a non-empty array replaces the category set."
        ),
    )

    @field_validator("device_code", mode="before")
    @classmethod
    def normalize_device_code_field(cls, value: object) -> object:
        if isinstance(value, str):
            return normalize_device_code(value)
        return value

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("category_ids")
    @classmethod
    def deduplicate_category_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def validate_non_nullable_fields(self) -> Self:
        _validate_non_nullable_updates(self, ("device_code", "name"))
        return self


# Properties to return via API
class DevicePublic(DeviceBase):
    status: DeviceStatus
    id: uuid.UUID
    version: int
    responsible_user_id: uuid.UUID | None = None
    categories: list[DeviceCategoryPublic] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DevicesPublic(SQLModel):
    data: list[DevicePublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)
