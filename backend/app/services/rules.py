"""Rules as data (constitution VII, spec FR-042, FR-047, FR-097, research R-09).

Entitlements, scheme criteria and CPF rates live in reviewed YAML files under ``app/data/rules``. A rule is *usable* only when it
has an official https source on an approved host, a ``verified_by`` and ``verified_on`` (not in the future) and the requested
date falls inside ``valid_from`` and ``valid_until``. Anything else is reported as unavailable with a reason, so the features that
depend on it degrade to "check the official page" instead of guessing. Nothing here makes a network request.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from app.schemas.guidance import APPROVED_HOSTS

RULES_DIR = Path(__file__).resolve().parents[1] / "data" / "rules"
RULE_FILES = ("retrenchment.yml", "schemes.yml", "cpf.yml")
DISCLAIMER = "General information, not legal advice. Check the official page for the current rules."
MAX_FILE_BYTES = 256 * 1024


class RuleStatus(StrEnum):
    AVAILABLE = "available"
    MISSING = "missing"
    UNVERIFIED = "unverified"
    NOT_YET_VALID = "not_yet_valid"
    EXPIRED = "expired"


@dataclass(frozen=True)
class Rule:
    key: str
    kind: str
    value: Any
    source_url: str
    verified_on: date
    verified_by: str
    valid_from: date
    valid_until: date | None = None
    page_published: date | None = None
    quote: str | None = None

    def citation(self) -> dict[str, Any]:
        return {
            "rule_key": self.key,
            "source_url": self.source_url,
            "verified_on": self.verified_on.isoformat(),
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
        }


@dataclass(frozen=True)
class RuleLookup:
    status: RuleStatus
    rule: Rule | None = None

    @property
    def available(self) -> bool:
        return self.status is RuleStatus.AVAILABLE and self.rule is not None

    def unavailable(self) -> dict[str, Any]:
        return {"available": False, "reason": f"rule_{self.status.value}"}


@dataclass
class RuleSet:
    rules: dict[str, Rule] = field(default_factory=dict)
    unverified: dict[str, str] = field(default_factory=dict)  # key -> why it cannot be used
    errors: list[str] = field(default_factory=list)  # structural problems (bad host, bad date, duplicate key, bad file)

    def lookup(self, key: str, on: date | None = None) -> RuleLookup:
        on = on or date.today()
        rule = self.rules.get(key)
        if rule is None:
            return RuleLookup(RuleStatus.UNVERIFIED if key in self.unverified else RuleStatus.MISSING)
        if on < rule.valid_from:
            return RuleLookup(RuleStatus.NOT_YET_VALID, rule)
        if rule.valid_until is not None and on > rule.valid_until:
            return RuleLookup(RuleStatus.EXPIRED, rule)
        return RuleLookup(RuleStatus.AVAILABLE, rule)

    def version(self, keys: list[str] | None = None) -> str:
        """Latest verification date among the named (or all) rules, used to label a result with the rules it used."""
        chosen = [self.rules[k] for k in (keys or list(self.rules)) if k in self.rules]
        return max((r.verified_on for r in chosen), default=date.min).isoformat()


def _as_date(value: Any, *, name: str) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    raise ValueError(f"{name} must be a date")


def _source_ok(url: Any) -> bool:
    if not isinstance(url, str) or len(url) > 2048:
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.hostname in APPROVED_HOSTS and not parts.username and parts.port is None


def parse_rules(documents: dict[str, Any], *, today: date | None = None) -> RuleSet:
    """Build a RuleSet from already-parsed YAML documents (file name -> mapping)."""
    today = today or date.today()
    result = RuleSet()
    for filename, document in documents.items():
        if not isinstance(document, dict) or not isinstance(document.get("rules"), list):
            result.errors.append(f"{filename}: top level must be a mapping with a 'rules' list")
            continue
        for index, raw in enumerate(document["rules"]):
            where = f"{filename}[{index}]"
            if not isinstance(raw, dict) or not isinstance(raw.get("rule_key"), str):
                result.errors.append(f"{where}: missing rule_key")
                continue
            key = raw["rule_key"]
            where = f"{filename}:{key}"
            if key in result.rules or key in result.unverified:
                result.errors.append(f"{where}: duplicate rule_key")
                continue
            if not _source_ok(raw.get("source_url")):
                result.errors.append(f"{where}: source_url must be https on an approved host")
                result.unverified[key] = "bad_source"
                continue
            try:
                verified_on = _as_date(raw.get("verified_on"), name="verified_on")
                valid_from = _as_date(raw.get("valid_from"), name="valid_from")
                valid_until = _as_date(raw.get("valid_until"), name="valid_until")
                page_published = _as_date(raw.get("page_published"), name="page_published")
            except ValueError as error:
                result.errors.append(f"{where}: {error}")
                result.unverified[key] = "bad_date"
                continue
            verified_by = raw.get("verified_by")
            if verified_on is None or not isinstance(verified_by, str) or not verified_by.strip():
                result.unverified[key] = "no_verification"
                continue
            if verified_on > today:
                result.errors.append(f"{where}: verified_on is in the future")
                result.unverified[key] = "bad_date"
                continue
            valid_from = valid_from or verified_on
            if valid_until is not None and valid_until <= valid_from:
                result.errors.append(f"{where}: valid_until must be after valid_from")
                result.unverified[key] = "bad_date"
                continue
            if "value" not in raw or raw["value"] is None:
                result.unverified[key] = "no_value"
                continue
            quote = raw.get("quote")
            result.rules[key] = Rule(
                key=key,
                kind=str(raw.get("kind", "")),
                value=raw["value"],
                source_url=raw["source_url"],
                verified_on=verified_on,
                verified_by=verified_by.strip(),
                valid_from=valid_from,
                valid_until=valid_until,
                page_published=page_published,
                quote=quote if isinstance(quote, str) else None,
            )
    return result


def load_rule_files(directory: Path = RULES_DIR, filenames: tuple[str, ...] = RULE_FILES, *, today: date | None = None) -> RuleSet:
    documents: dict[str, Any] = {}
    errors: list[str] = []
    for name in filenames:
        path = directory / name
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                errors.append(f"{name}: file too large")
                continue
            documents[name] = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError, UnicodeDecodeError):
            errors.append(f"{name}: unreadable")
    ruleset = parse_rules(documents, today=today)
    ruleset.errors.extend(errors)
    return ruleset


@lru_cache(maxsize=1)
def get_rules() -> RuleSet:
    """Shipped rules, loaded once per process. Tests that need other rules call ``parse_rules`` directly."""
    return load_rule_files()


def clear_rules_cache() -> None:
    get_rules.cache_clear()
