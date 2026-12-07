"""Adapter interface.

Each adapter has two parts:
- ``parse_*`` functions: pure, take raw bytes, return records. Tests call these with recorded fixtures.
- ``fetch()``: downloads the raw payloads and calls the parse functions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import ClassVar

from pipeline.http import Http
from pipeline.models import Observation, OfficialAlert, SourceRef


@dataclass
class FetchResult:
    observations: list[Observation] = field(default_factory=list)
    # None means "this adapter does not report alerts". [] means "reports alerts, none active".
    alerts: list[OfficialAlert] | None = None
    # alert id -> raw bytes of the issuer's payload for that alert (stored in history/_raw/)
    raw_alerts: dict[str, bytes] = field(default_factory=dict)
    # Structured data for the theme page that is not a time series, e.g. a breakdown table.
    extras: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


class Adapter:
    id: ClassVar[str]
    publisher: ClassVar[str]
    licence: ClassVar[str] = "Open Government Licence v3.0"
    attribution: ClassVar[str]
    official: ClassVar[bool] = True
    #: How often the pipeline calls this adapter. Use the lowest cadence that answers the question.
    cadence_minutes: ClassVar[int] = 15
    #: Data older than this is shown as stale.
    stale_after_minutes: ClassVar[int] = 60
    themes: ClassVar[tuple[str, ...]] = ()
    requires_secrets: ClassVar[tuple[str, ...]] = ()
    #: Issuers of the official alerts this adapter reports.
    issuers: ClassVar[tuple[str, ...]] = ()

    def source(self, url: str, sub: str | None = None) -> SourceRef:
        from pipeline.http import redact_url

        return SourceRef(
            id=f"{self.id}.{sub}" if sub else self.id,
            publisher=self.publisher,
            url=redact_url(url),
            licence=self.licence,
            attribution=self.attribution,
            official=self.official,
        )

    def fetch(self, http: Http, now: datetime) -> FetchResult:  # pragma: no cover - network
        raise NotImplementedError
