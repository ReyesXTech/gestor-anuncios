"""Onboarding and workspace settings schemas."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class OnboardingStep(BaseModel):
    key: str
    label: str
    done: bool
    hint: str | None = None


class OnboardingStatusOut(BaseModel):
    needs_onboarding: bool
    completed: bool
    counts: dict[str, int]
    steps: list[OnboardingStep]


class TenantSettingsIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    currency: str = Field(min_length=3, max_length=10)
    timezone: str = Field(min_length=1, max_length=60)

    @field_validator("currency")
    @classmethod
    def _currency(cls, v: str) -> str:
        v = v.upper().strip()
        if v not in {"CUP", "USD", "MLC", "EUR"}:
            raise ValueError("currency must be CUP, USD, MLC or EUR")
        return v

    @field_validator("name", "timezone")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("value cannot be empty")
        return v


class TenantSettingsOut(BaseModel):
    id: UUID
    name: str
    slug: str
    currency: str
    timezone: str
    plan_code: str
    status: str
