from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import monotonic

Values = dict[str, int | float | None]


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Sample:
    values: Values
    received: float = field(default_factory=monotonic)
    timestamp: str = field(default_factory=timestamp)
