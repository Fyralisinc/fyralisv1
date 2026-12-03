"""Trusted local attention windows. Never mutate inquiry eligibility or reply permission."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator

from fyralis.foundation import Contract


class ContactWindow(Contract):
    weekdays: tuple[int, ...] = Field(min_length=1, max_length=7)
    start: str
    end: str

    @field_validator("weekdays")
    @classmethod
    def valid_days(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(value)) != len(value) or any(d < 0 or d > 6 for d in value):
            raise ValueError("Use distinct local weekdays from 0 (Monday) to 6")
        return value

    @field_validator("start", "end")
    @classmethod
    def local_time(cls, value: str) -> str:
        from datetime import time

        if len(value) != 5 or time.fromisoformat(value).isoformat(timespec="minutes") != value:
            raise ValueError("Use local HH:MM time")
        return value


class ContactPolicy(Contract):
    timezone: str
    windows: tuple[ContactWindow, ...] = Field(min_length=1, max_length=14)

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as error:
            raise ValueError("Use an IANA timezone") from error
        return value

    def allows_attention(self, instant: datetime) -> bool:
        if instant.tzinfo is None:
            raise ValueError("An aware instant is required")
        local = instant.astimezone(ZoneInfo(self.timezone))
        now = local.strftime("%H:%M")
        day = local.weekday()
        return any(
            (day in w.weekdays and w.start <= now < w.end)
            if w.start < w.end
            else (
                (day in w.weekdays and now >= w.start)
                or ((day - 1) % 7 in w.weekdays and now < w.end)
            )
            for w in self.windows
        )

    def next_transition(self, instant: datetime) -> datetime:
        """Minute-granularity policy, bounded to one full local weekly cycle plus DST."""
        initial = self.allows_attention(instant)
        candidate = instant.astimezone(UTC).replace(second=0, microsecond=0)
        for _ in range(8 * 24 * 60):
            candidate += timedelta(minutes=1)
            if self.allows_attention(candidate) != initial:
                return candidate
        return candidate
