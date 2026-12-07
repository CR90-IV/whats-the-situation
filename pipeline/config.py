"""Load config/themes.yaml and config/rules.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config"


@dataclass
class Indicator:
    id: str
    label: str
    theme: str
    kind: str = "value"
    unit: str = ""
    decimals: int = 0
    geography: str | None = None
    series_hours: int = 0
    tooltip: str = ""
    alerts: dict = field(default_factory=dict)

    def public(self) -> dict:
        d = {"id": self.id, "label": self.label, "kind": self.kind, "unit": self.unit, "decimals": self.decimals}
        if self.tooltip:
            d["tooltip"] = self.tooltip
        if self.geography:
            d["geography"] = self.geography
        return d


@dataclass
class Theme:
    id: str
    title: str
    icon: str
    scope: str
    page: bool
    headline: str
    indicators: list[Indicator]


@dataclass
class Rule:
    id: str
    version: int
    indicator: str
    level: str
    condition: dict
    plain_text: str
    rationale: str
    rationale_source: str

    @property
    def ref(self) -> str:
        return f"{self.id}.v{self.version}"

    def public(self) -> dict:
        return {"id": self.id, "version": self.version, "level": self.level, "plainText": self.plain_text,
                "rationale": self.rationale, "rationaleSource": self.rationale_source, "condition": self.condition}


@cache
def themes(path: Path = CONFIG / "themes.yaml") -> list[Theme]:
    raw = yaml.safe_load(path.read_text())["themes"]
    out = []
    for t in raw:
        inds = [Indicator(theme=t["id"], **i) for i in t["indicators"]]
        out.append(Theme(id=t["id"], title=t["title"], icon=t["icon"], scope=t["scope"], page=t.get("page", False),
                         headline=t["headline"], indicators=inds))
    return out


@cache
def rules(path: Path = CONFIG / "rules.yaml") -> list[Rule]:
    raw = yaml.safe_load(path.read_text())["rules"]
    out = [Rule(**r) for r in raw]
    ids = [r.id for r in out]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"Duplicate rule ids: {dupes}")
    for r in out:
        if r.level not in ("watch", "stressed", "critical"):
            raise ValueError(f"Rule {r.id}: level must be watch, stressed or critical")
        if r.condition.get("type") not in ("alert_active", "threshold", "baseline"):
            raise ValueError(f"Rule {r.id}: unknown condition type {r.condition.get('type')}")
    return out


def indicators_by_id() -> dict[str, Indicator]:
    return {i.id: i for t in themes() for i in t.indicators}
