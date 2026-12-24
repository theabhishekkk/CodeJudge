from __future__ import annotations

import re
from typing import Annotated, Any, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from codejudge.core.enums import Language


BCRYPT_MAX_BYTES = 72
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def is_storable_text(value: str) -> bool:
    """PostgreSQL text columns accept neither NUL characters nor lone surrogates."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\x00" not in value


def _require_storable_text(value: str) -> str:
    if not is_storable_text(value):
        raise ValueError("Must be valid UTF-8 text without NUL characters")
    return value


Text = Annotated[str, AfterValidator(_require_storable_text)]
Label = Annotated[Text, Field(max_length=255)]


class RegisterRequest(BaseModel):
    email: Text = Field(..., min_length=3, max_length=255)
    password: Text = Field(..., min_length=6)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not _EMAIL.fullmatch(normalized):
            raise ValueError("Enter a valid email address")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
            raise ValueError(f"Password must not exceed {BCRYPT_MAX_BYTES} bytes")
        return value


class LoginRequest(BaseModel):
    email: Text = Field(..., min_length=3, max_length=255)
    password: Text = Field(..., min_length=6)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProblemCreateRequest(BaseModel):
    title: Label = Field(..., min_length=1)
    statement: Text = Field(..., min_length=1)
    time_limit_ms: int = Field(default=2000, ge=100, le=30_000)
    memory_limit_mb: int = Field(default=256, ge=32, le=2048)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    topic: Text = Field(default="General", min_length=1, max_length=64)
    tests: list["TestCaseCreateRequest"] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_unique_ordinals(self) -> "ProblemCreateRequest":
        ordinals = [test.ordinal for test in self.tests]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("Test ordinals must be unique")
        return self


class TestCaseCreateRequest(BaseModel):
    ordinal: int = Field(ge=1, le=1_000_000)
    input: Text
    expected_output: Text
    is_hidden: bool = False


class SubmissionCreateRequest(BaseModel):
    problem_id: int
    language_id: str = Language.PYTHON3.value
    source_code: Text = Field(..., min_length=1, max_length=65536)
    model_name: Optional[Label] = None
    sample_id: Optional[Label] = None

    @field_validator("language_id")
    @classmethod
    def validate_language(cls, value: str) -> str:
        if value not in {item.value for item in Language}:
            raise ValueError("Unsupported language")
        return value


class SubmissionResponse(BaseModel):
    id: str
    status: str


class BatchCreateRequest(BaseModel):
    name: Optional[Label] = None
    model_name: Optional[Label] = None
    repeats: int = Field(default=1, ge=1, le=10)
    items: list[Any] = Field(min_length=1)


class BatchResponse(BaseModel):
    id: str
    total: int
    status: str


class UserOut(BaseModel):
    id: int
    email: str
    role: str
    model_config = ConfigDict(from_attributes=True)


class ProblemOut(BaseModel):
    id: int
    title: str
    statement: str
    time_limit_ms: int
    memory_limit_mb: int
    difficulty: str
    topic: str
    dataset: Optional[str] = None
    external_id: Optional[str] = None
    entry_point: Optional[str] = None
    progress: Optional[Literal["solved", "attempted"]] = None
    model_config = ConfigDict(from_attributes=True)


class ProblemSampleOut(BaseModel):
    ordinal: int
    input: str
    expected_output: str


class ProblemDetailOut(ProblemOut):
    sample_tests: list[ProblemSampleOut]


class SubmissionOut(BaseModel):
    id: str
    user_id: int
    problem_id: int
    language_id: str
    source_code: str
    status: str
    verdict: Optional[str] = None
    detail: Optional[str] = None
    max_time_ms: Optional[int] = None
    max_memory_kb: Optional[int] = None
    model_name: Optional[str] = None
    sample_id: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)
