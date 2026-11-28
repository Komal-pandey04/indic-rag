from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="", max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    preferences: dict[str, Any] | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    name: str
    preferences: dict
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workspace: str
    filename: str
    size_bytes: int
    page_count: int
    status: str
    progress: float
    error: str | None
    warnings: list
    doc_metadata: dict
    created_at: datetime
    last_opened_at: datetime | None


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    document_ids: list[str] = []
    source: Literal["text", "voice"] = "text"


class RegenerateIn(BaseModel):
    message_id: str


class FeedbackIn(BaseModel):
    value: Literal["up", "down"] | None


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationCreate(BaseModel):
    title: str = "New chat"
    document_ids: list[str] = []
