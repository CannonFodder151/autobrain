"""Schemas for shareable history packs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

OptionalHistoryField = Literal["rego", "nickname"]

class HistoryPackCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_in_hours: int = Field(default=168, ge=1, le=720)
    format: Literal["zip", "pdf"] = "zip"
    include_fields: list[OptionalHistoryField] = []
    confirm_include_fields: bool = False

    @field_validator("include_fields")
    @classmethod
    def _dedupe(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def _require_confirmation(self):
        if self.include_fields and not self.confirm_include_fields:
            raise ValueError(
                "Explicit owner confirmation (confirm_include_fields=true) is required "
                "to include rego or nickname in a history pack."
            )
        return self

class HistoryPackOut(BaseModel):
    id: str
    url: str
    expires_at: datetime
