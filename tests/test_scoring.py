"""Scoring model correctness tests (weights, bounds, tiers, comparative ranking)."""

from __future__ import annotations

from pathlib import Path

from services.extractor import extract_text
from services.parser import parse_resume
from services.scorer import WEIGHTS, classify_tier, score_resume


def test_weights_sum_to_one():
    assert round(sum(WEIGHTS.values()), 6) == 1.0


def test_strong_resume_scores_significantly_higher_than_draft(sample_resume_dir: Path):
    strong_text, _ = extract_text(sample_resume_dir / "maya_lin_senior_backend.txt")
    strong_parsed = parse_resume(strong_text)
    strong_score = score_resume(strong_text, strong_parsed)

    draft_text, _ = extract_text(sample_resume_dir / "jordan_lee_junior_draft.txt")
    draft_parsed = parse_resume(draft_text)
    draft_score = score_resume(draft_text, draft_parsed)

    # All scores within [0, 100]
    for res in (strong_score, draft_score):
        for key in ("impact_score", "brevity_score", "style_score", "soft_skills_score", "overall_score"):
            assert 0.0 <= res[key] <= 100.0

    # Verify exact weighted formula
    expected_overall = round(
        WEIGHTS["impact"] * strong_score["impact_score"]
        + WEIGHTS["brevity"] * strong_score["brevity_score"]
        + WEIGHTS["style"] * strong_score["style_score"]
        + WEIGHTS["soft_skills"] * strong_score["soft_skills_score"],
        1,
    )
    assert strong_score["overall_score"] == expected_overall

    # Strong senior resume beats sparse first-person draft decisively
    assert strong_score["overall_score"] >= 75.0
    assert draft_score["overall_score"] < 50.0
    assert strong_score["overall_score"] - draft_score["overall_score"] >= 35.0
    assert strong_score["impact_score"] > draft_score["impact_score"]
    assert strong_score["style_score"] > draft_score["style_score"]
    assert strong_score["soft_skills_score"] > draft_score["soft_skills_score"]


def test_tier_classification_boundaries():
    assert classify_tier(85.0) == "Strong Match"
    assert classify_tier(80.0) == "Strong Match"
    assert classify_tier(72.5) == "Qualified"
    assert classify_tier(65.0) == "Qualified"
    assert classify_tier(55.0) == "Developing"
    assert classify_tier(49.9) == "Needs Review"


def test_recommendations_highlight_missing_elements(sample_resume_dir: Path):
    draft_text, _ = extract_text(sample_resume_dir / "jordan_lee_junior_draft.txt")
    draft_parsed = parse_resume(draft_text)
    result = score_resume(draft_text, draft_parsed)
    joined = " ".join(result["recommendations"]).lower()

    assert "metric" in joined
    assert "phone" in joined
    assert "first-person" in joined
