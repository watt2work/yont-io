"""One simulated measurement and its yont.io telemetry message."""

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True, slots=True)
class Sample:
    site_id: str
    equipment_id: str
    signal: str
    source_time: datetime
    value: float | None
    unit: str
    quality: str = "good"
    derived: bool = False  # computed by the simulator, not a modelled sensor reading

    def to_yont_io(self, source: str, epoch: str, revision: int = 1) -> dict:
        """Return the message published on `yont-io/v1/{site}/in/{source}/telemetry`.

        Field names follow the existing fixtures.
        `record_id` is stable for a given epoch, equipment, signal and second, so a replay
        of the same seed deduplicates instead of creating new rows.
        """
        at = self.source_time.astimezone(UTC)
        return {
            "site_id": self.site_id,
            "source": source,
            "equipment_id": self.equipment_id,
            "signal": self.signal,
            "epoch": epoch,
            "record_id": f"{epoch}:{self.equipment_id}:{self.signal}:{int(at.timestamp())}",
            "revision": revision,
            "source_time": at.isoformat(),
            "value": None if self.value is None else round(self.value, 4),
            "unit": self.unit,
            "quality": self.quality,
        }


def utc(text: str) -> datetime:
    """Parse an ISO time and require an explicit zone, as yont.io stores UTC."""
    at = datetime.fromisoformat(text)
    if at.tzinfo is None:
        raise ValueError("Time must include a UTC offset, for example 2026-01-01T00:00:00Z")
    return at.astimezone(UTC)
