
from pydantic import ValidationError

from app.schemas.roadmaps import RoadmapCreateRequest
from app.services.roadmaps import build_roadmap, roadmap_focus_for_role, safe_milestones


def test_business_logic_roadmap_schema_deduplicates_skills_and_rejects_html() -> None:
    request = RoadmapCreateRequest(
        target_role="Security Analyst",
        target_level="JUNIOR",
        timeline_months=6,
        current_skills=["Python", " python ", "SQL"],
        notes="Building portfolio evidence",
    )

    assert request.current_skills == ["Python", "SQL"]

    try:
        RoadmapCreateRequest(
            target_role="<script>alert(1)</script>",
            target_level="JUNIOR",
            timeline_months=6,
            current_skills=[],
        )
    except ValidationError as exc:
        assert "Invalid target_role" in str(exc) or "Invalid target role" in str(exc)
    else:
        raise AssertionError("HTML target role should be rejected")


def test_business_logic_generated_roadmap_uses_role_specific_focus_and_bounds_milestones() -> None:
    request = RoadmapCreateRequest(
        target_role="Cloud Security Engineer",
        target_level="MID",
        timeline_months=8,
        current_skills=["Python"],
    )

    assert roadmap_focus_for_role(request.target_role) == [
        "secure coding basics",
        "threat modeling",
        "security testing evidence",
    ]

    roadmap = build_roadmap(request)
    milestones = safe_milestones(roadmap["milestones"], timeline_months=request.timeline_months)

    assert len(milestones) == 4
    assert milestones[0]["month"] == 1
    assert milestones[-1]["month"] == 8
    assert all(1 <= milestone["month"] <= 8 for milestone in milestones)
