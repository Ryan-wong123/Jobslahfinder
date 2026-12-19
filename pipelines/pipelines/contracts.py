"""Data contracts and batch validation (FR-055, FR-056, research R-05).

A contract says what a dataset must look like: its columns, types, ranges, allowed values, uniqueness, ordering rules and (for
quarterly series) that no period is missing. ``validate`` applies it to a landed batch and returns named check results (counts
only, never row contents) plus the typed rows. A batch with any failed ``error`` check is quarantined by the caller and never
reaches staging, so the previously promoted data stays live.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

import yaml

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
COLUMN_TYPES = {"int", "number", "text", "quarter"}
RULE_TYPES = {"ordered", "single_value"}
INT_RE = re.compile(r"^-?\d{1,18}$")
NUMBER_RE = re.compile(r"^-?\d{1,15}(\.\d{1,6})?$")
QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$")


class ContractError(ValueError):
    """A contract file is malformed (a programming or review error, not a data problem)."""


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    nullable: bool = False
    min: float | None = None
    max: float | None = None
    max_length: int | None = None
    enum: tuple[str, ...] | None = None
    suppressed_values: tuple[str, ...] = ()


@dataclass(frozen=True)
class Series:
    period_column: str
    group_by: tuple[str, ...]
    contiguous: bool


@dataclass(frozen=True)
class Contract:
    source: str
    staging_table: str
    min_rows: int
    columns: tuple[Column, ...]
    unique: tuple[tuple[str, ...], ...] = ()
    row_rules: tuple[dict[str, Any], ...] = ()
    series: Series | None = None
    derived: tuple[dict[str, str], ...] = ()

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)


@dataclass(frozen=True)
class CheckResult:
    name: str
    passed: bool
    observed: dict[str, Any] = field(default_factory=dict)
    severity: str = "error"


@dataclass
class ValidationResult:
    checks: list[CheckResult]
    rows: list[dict[str, Any]]

    @property
    def ok(self) -> bool:
        return all(c.passed for c in self.checks if c.severity == "error")

    @property
    def failed(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]


def quarter_start(value: str) -> str:
    """'2026-Q2' to '2026-04-01' (ISO date text)."""
    match = QUARTER_RE.match(value)
    if match is None:
        raise ValueError("not a quarter")
    return f"{match.group(1)}-{3 * (int(match.group(2)) - 1) + 1:02d}-01"


def _quarter_index(value: str) -> int:
    match = QUARTER_RE.match(value)
    assert match is not None
    return int(match.group(1)) * 4 + int(match.group(2)) - 1


# ------------------------------------------------------------------ loading ---------------------------------------------------

def parse_contract(document: Any) -> Contract:
    if not isinstance(document, dict):
        raise ContractError("contract must be a mapping")
    try:
        columns = tuple(
            Column(
                name=str(c["name"]), type=str(c["type"]), nullable=bool(c.get("nullable", False)),
                min=c.get("min"), max=c.get("max"), max_length=c.get("max_length"),
                enum=tuple(c["enum"]) if c.get("enum") else None, suppressed_values=tuple(c.get("suppressed_values") or ()),
            )
            for c in document["columns"]
        )
        contract = Contract(
            source=str(document["source"]), staging_table=str(document["staging_table"]), min_rows=int(document["min_rows"]),
            columns=columns,
            unique=tuple(tuple(u) for u in document.get("unique") or ()),
            row_rules=tuple(document.get("row_rules") or ()),
            series=Series(
                period_column=str(document["series"]["period_column"]),
                group_by=tuple(document["series"].get("group_by") or ()),
                contiguous=bool(document["series"].get("contiguous", False)),
            ) if document.get("series") else None,
            derived=tuple(document.get("derived") or ()),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ContractError(f"contract is missing or has a bad field: {type(error).__name__}") from error
    names = contract.column_names
    if len(set(names)) != len(names):
        raise ContractError("duplicate column names")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,62}", contract.staging_table):
        raise ContractError("staging_table must be a plain lower-case identifier")
    for column in columns:
        if column.type not in COLUMN_TYPES or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", column.name):
            raise ContractError(f"bad column {column.name!r}")
    for key in contract.unique:
        if not set(key) <= set(names):
            raise ContractError("unique key names an unknown column")
    for rule in contract.row_rules:
        if rule.get("type") not in RULE_TYPES or not set(rule.get("columns") or [rule.get("column")]) <= set(names):
            raise ContractError(f"bad row rule {rule.get('name')!r}")
    if contract.series and not {contract.series.period_column, *contract.series.group_by} <= set(names):
        raise ContractError("series names an unknown column")
    for item in contract.derived:
        if item.get("kind") != "quarter_start" or item.get("from") not in names:
            raise ContractError("unsupported derived column")
    return contract


def load_contract(path: Path) -> Contract:
    try:
        return parse_contract(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError) as error:
        raise ContractError("contract unreadable") from error


def load_contracts(directory: Path = CONTRACTS_DIR) -> dict[str, Contract]:
    result: dict[str, Contract] = {}
    for path in sorted(directory.glob("*.yml")):
        contract = load_contract(path)
        if contract.source in result:
            raise ContractError(f"two contracts for {contract.source}")
        result[contract.source] = contract
    return result


# ---------------------------------------------------------------------- parsing ------------------------------------------------

def _parse(column: Column, raw: str | None) -> tuple[Any, str | None]:
    """Return ``(typed value, problem)`` where problem is one of null, type, range, enum, length or None."""
    value = None if raw is None else raw.strip()
    if value is None or value == "":
        return None, None if column.nullable else "null"
    if value in column.suppressed_values:
        return None, "suppressed"
    if column.enum is not None and value not in column.enum:
        return None, "enum"
    if column.type == "text":
        if column.max_length is not None and len(value) > column.max_length:
            return None, "length"
        return value, None
    if column.type == "quarter":
        return (value, None) if QUARTER_RE.match(value) else (None, "type")
    if column.type == "int":
        if not INT_RE.match(value):
            return None, "type"
        typed: Any = int(value)
    else:
        if not NUMBER_RE.match(value):
            return None, "type"
        try:
            typed = Decimal(value)
        except InvalidOperation:  # pragma: no cover - the regex already prevents this
            return None, "type"
    if (column.min is not None and typed < column.min) or (column.max is not None and typed > column.max):
        return None, "range"
    return typed, None


def validate(
    contract: Contract,
    header: list[str],
    rows: Iterable[dict[str, str]],
    *,
    previous_row_count: int | None = None,
) -> ValidationResult:
    materialised = list(rows)
    checks: list[CheckResult] = []

    expected, actual = set(contract.column_names), set(header)
    checks.append(CheckResult(
        "schema.columns", expected == actual and len(header) == len(actual),
        {"missing": sorted(expected - actual), "unexpected": sorted(actual - expected), "duplicates": len(header) - len(actual)},
    ))
    checks.append(CheckResult("rows.min", len(materialised) >= contract.min_rows, {"rows": len(materialised), "min_rows": contract.min_rows}))
    if previous_row_count:
        floor = int(previous_row_count * 0.9)
        checks.append(CheckResult(
            "rows.not_far_below_previous", len(materialised) >= floor,
            {"rows": len(materialised), "previous_rows": previous_row_count, "floor": floor},
        ))
    if not checks[0].passed:
        return ValidationResult(checks, [])  # nothing else is meaningful without the expected columns

    problems = {c.name: {"null": 0, "type": 0, "range": 0, "enum": 0, "length": 0} for c in contract.columns}
    suppressed = {c.name: 0 for c in contract.columns}
    typed_rows: list[dict[str, Any]] = []
    for raw in materialised:
        typed: dict[str, Any] = {}
        for column in contract.columns:
            value, problem = _parse(column, raw.get(column.name))
            typed[column.name] = value
            if problem == "suppressed":
                suppressed[column.name] += 1
            elif problem:
                problems[column.name][problem] += 1
        for item in contract.derived:
            source_value = typed.get(item["from"])
            typed[item["name"]] = quarter_start(source_value) if source_value else None
        typed_rows.append(typed)
    for column in contract.columns:
        counts = problems[column.name]
        for kind in ("null", "type", "range", "enum", "length"):
            applies = {
                "null": not column.nullable, "type": True, "range": column.min is not None or column.max is not None,
                "enum": column.enum is not None, "length": column.max_length is not None,
            }[kind]
            if applies:
                checks.append(CheckResult(f"col.{column.name}.{kind}", counts[kind] == 0, {"bad_rows": counts[kind]}))
        if column.suppressed_values:
            checks.append(CheckResult(f"col.{column.name}.suppressed_marker", True, {"suppressed_rows": suppressed[column.name]}, "info"))

    for key in contract.unique:
        seen: set[tuple] = set()
        duplicates = 0
        for row in typed_rows:
            tup = tuple(row[k] for k in key)
            if tup in seen:
                duplicates += 1
            seen.add(tup)
        checks.append(CheckResult(f"unique.{'+'.join(key)}", duplicates == 0, {"duplicate_rows": duplicates}))

    for rule in contract.row_rules:
        if rule["type"] == "ordered":
            names = rule["columns"]
            bad = sum(
                1 for row in typed_rows
                if all(row[n] is not None for n in names) and any(row[a] > row[b] for a, b in zip(names, names[1:]))
            )
            checks.append(CheckResult(f"rule.{rule['name']}", bad == 0, {"violating_rows": bad}))
        elif rule["type"] == "single_value":
            distinct = len({row[rule["column"]] for row in typed_rows})
            checks.append(CheckResult(f"rule.{rule['name']}", distinct <= 1, {"distinct_values": distinct}))

    if contract.series and contract.series.contiguous:
        groups: dict[tuple, list[int]] = {}
        for row in typed_rows:
            period = row[contract.series.period_column]
            if period is None:
                continue
            groups.setdefault(tuple(row[g] for g in contract.series.group_by), []).append(_quarter_index(period))
        missing = 0
        for indexes in groups.values():
            span = max(indexes) - min(indexes) + 1
            missing += span - len(set(indexes))
        checks.append(CheckResult("series.contiguous_periods", missing == 0, {"series": len(groups), "missing_periods": missing}))

    return ValidationResult(checks, typed_rows)
