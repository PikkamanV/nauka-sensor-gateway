from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class ExponentialBackoff:
    def __init__(self, minimum: float = 1.0, maximum: float = 60.0) -> None:
        self.minimum = minimum
        self.maximum = maximum
        self.current = minimum

    def reset(self) -> None:
        self.current = self.minimum

    def next(self) -> float:
        value = self.current
        self.current = min(self.maximum, self.current * 2)
        return value
