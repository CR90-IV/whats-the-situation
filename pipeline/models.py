"""Core data model. Mirrors section 3 of the project plan.

The frontend reads these records as JSON, so field names are camelCase on the wire.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

Status = Literal["normal", "watch", "stressed", "critical", "unknown"]

# Order of severity. "unknown" sorts below "normal" so that a known status always wins.
STATUS_ORDER: dict[str, int] = {"unknown": -1, "normal": 0, "watch": 1, "stressed": 2, "critical": 3}


class Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="forbid")

    def dump(self) -> dict:
        return self.model_dump(mode="json", by_alias=True, exclude_none=True)


class SourceRef(Model):
    id: str  # "elexon.fuelinst"
    publisher: str  # "Elexon"
    url: str  # exact request URL, keys removed
    licence: str
    attribution: str
    official: bool


class Observation(Model):
    indicator: str  # "elec.gen.wind"
    time: datetime  # UTC time the value applies to
    value: float | str
    unit: str
    geography: str = "GB"
    source: SourceRef
    published_at: datetime | None = None
    fetched_at: datetime


class OfficialAlert(Model):
    id: str  # stable id from the issuer where possible
    issuer: str  # "Met Office", "NESO", "National Gas", "EA", "UKHSA"
    type: str  # "Weather warning: wind"
    level: str  # issuer's own level, unchanged
    issued_at: datetime
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    areas: list[str] = Field(default_factory=list)
    issuer_text: str  # issuer's headline, unchanged
    source_url: str  # link to the issuer's page for this alert
    raw_ref: str = ""  # path to the stored raw payload (set by the pipeline)
    fetched_at: datetime
    source_id: str = ""  # adapter source id that produced the alert


class Input(Model):
    name: str
    value: float | str
    unit: str
    observed_at: datetime
    source: str
    fetched_at: datetime | None = None


class Baseline(Model):
    p10: float
    p50: float
    p90: float
    p25: float | None = None
    p75: float | None = None
    method: str
    years: str
    provisional: bool = False


class Assessment(Model):
    indicator: str
    status: Status
    rule_id: str  # "elec.margin.v3"
    rule_text: str
    inputs: list[Input] = Field(default_factory=list)
    threshold: str | None = None
    baseline: Baseline | None = None
    triggered_by_alerts: list[str] = Field(default_factory=list)
    reason: str
    since: datetime
    previous_status: Status | None = None
    stale: bool = False
    confidence_notes: list[str] = Field(default_factory=list)
    rules_checked: list[str] = Field(default_factory=list)


class Event(Model):
    """One line of the events log (history/_events/YYYY/MM.jsonl)."""

    time: datetime
    kind: Literal[
        "alert.new",
        "alert.update",
        "alert.end",
        "status.change",
        "source.failure",
        "source.recovery",
    ]
    theme: str | None = None
    issuer: str | None = None
    subject: str  # alert id, indicator id or source id
    title: str  # one plain sentence
    detail: dict = Field(default_factory=dict)
