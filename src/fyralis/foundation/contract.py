from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    """Base for every wire/public value: immutable, strict, and closed to extra fields."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
