"""T145: every published figure is regenerated from the marts and matches an independent calculation from the raw files (SC-103).
Needs PostgreSQL (skipped when unreachable)."""
from __future__ import annotations

import csv
import io
import statistics
from pathlib import Path

import pytest

from pipelines.analysis import collect, render_markdown
from pipelines.local import LocalFiles
from pipelines.runner import Pipeline

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"


def rows(name):
    return list(csv.DictReader(io.StringIO((FIXTURES / name).read_text(encoding="utf-8-sig"))))


@pytest.fixture()
def findings(engine, registry, contracts, fixture_dir):
    Pipeline(engine, registry, contracts, LocalFiles(fixture_dir)).run()
    with engine.connect() as conn:
        return collect(conn)


def test_the_committed_analysis_is_exactly_what_the_pipeline_regenerates(findings) -> None:
    committed = (REPO / "docs" / "ANALYSIS.md").read_text(encoding="utf-8")
    assert render_markdown(findings) == committed, "docs/ANALYSIS.md is stale: run `python -m pipelines analyse --write docs/ANALYSIS.md`"


def test_headline_numbers_match_an_independent_calculation_from_the_raw_files(findings) -> None:
    six = rows("reentry_6m_quarterly_overall.csv")
    latest = six[-1]
    assert findings["series"]["latest_quarter"] == latest["quarter"] == "2026-Q2"
    assert findings["series"]["latest_6m"] == float(latest["reentry_rate_6mth"])
    assert findings["series"]["lower_quarters"] == sum(1 for r in six if float(r["reentry_rate_6mth"]) < float(latest["reentry_rate_6mth"]))
    ten = [float(r["reentry_rate_6mth"]) for r in six if "2010-Q1" <= r["quarter"] <= "2019-Q4"]
    assert findings["series"]["avg_2010_2019"] == pytest.approx(statistics.mean(ten), abs=1e-9)
    peak = max(six, key=lambda r: float(r["reentry_rate_6mth"]))
    assert (findings["series"]["peak"]["quarter"], findings["series"]["peak"]["rate"]) == (peak["quarter"], float(peak["reentry_rate_6mth"]))


def test_the_published_figures_agree_with_what_the_ministry_reported(findings) -> None:
    """Independent public statements (Parliament reply, 6 Oct 2026, as reported by CNA): the 6-month re-entry rate fell from 60.7% to 54.9%
    and, for people in their 50s, from 51.8% to 41.9%."""
    assert (findings["series"]["previous_6m"], findings["series"]["latest_6m"]) == (60.7, 54.9)
    assert findings["ages"]["50 - 59"] == (41.9, 51.8)


def test_age_and_occupation_tables_match_the_raw_files(findings) -> None:
    ages = {(r["quarter"], r["age1"]): r["reentry_rate_6mth"] for r in rows("reentry_6m_quarterly_by_age.csv")}
    for band, (now, before) in findings["ages"].items():
        assert now == float(ages[("2026-Q2", band)]) and before == float(ages[("2026-Q1", band)])
    occupations = {(r["quarter"], r["occupation1"]): r["reentry_rate_6mth"] for r in rows("reentry_6m_quarterly_by_occupation.csv")}
    for group, (now, before) in findings["occupations"].items():
        assert now == float(occupations[("2026-Q2", group)]) and before == float(occupations[("2026-Q1", group)])


def test_vacancy_and_wage_figures_match_the_raw_files(findings) -> None:
    vacancy = rows("job_vacancy_to_unemployed_ratio_quarterly.csv")
    assert findings["vacancy"]["latest"] == float(vacancy[-1]["jv_to_ue"]) == 1.48
    assert findings["vacancy"]["peak"]["ratio"] == max(float(r["jv_to_ue"]) for r in vacancy)
    wages = rows("resident_occupational_wages_2025.csv")
    medians = [float(r["mthly_gross_wage_50_pctile"]) for r in wages]
    assert findings["wage"]["occupations"] == len(wages) == 523
    assert findings["wage"]["median_of_medians"] == pytest.approx(statistics.median(medians))
    assert findings["wage"]["at_or_below_limit"] == sum(1 for m in medians if m <= 5000) == 296


def test_the_correlation_matches_numpy_free_pearson(findings) -> None:
    six = {r["quarter"]: float(r["reentry_rate_6mth"]) for r in rows("reentry_6m_quarterly_overall.csv")}
    vac = {r["quarter"]: float(r["jv_to_ue"]) for r in rows("job_vacancy_to_unemployed_ratio_quarterly.csv")}
    common = sorted(set(six) & set(vac))
    x, y = [six[q] for q in common], [vac[q] for q in common]
    mean_x, mean_y = statistics.mean(x), statistics.mean(y)
    r = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y)) / (
        sum((a - mean_x) ** 2 for a in x) ** 0.5 * sum((b - mean_y) ** 2 for b in y) ** 0.5
    )
    assert float(findings["vacancy"]["corr_all"][0]) == pytest.approx(r, abs=1e-9)
    assert findings["vacancy"]["corr_all"][1] == len(common) == 106


def test_the_text_states_its_limits_and_never_claims_cause(findings) -> None:
    text = render_markdown(findings)
    assert "not evidence of cause" in text.lower() and "Method and limits" in text and "Singapore Open Data Licence" in text
    assert "Not endorsed by the Singapore Government" in text
    for banned in ("because of the", "caused by", "will rise", "will fall", "guarantee"):
        assert banned not in text
