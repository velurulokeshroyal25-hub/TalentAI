"""Multi-dimensional resume scoring model (Impact, Brevity, Style, Soft Skills)."""

from __future__ import annotations

import re
from typing import Any

WEIGHTS = {
    "impact": 0.30,
    "brevity": 0.20,
    "style": 0.25,
    "soft_skills": 0.25,
}

ACTION_VERBS = {
    "achieved", "accelerated", "architected", "automated", "built", "created",
    "decreased", "delivered", "deployed", "designed", "developed", "drove",
    "engineered", "enhanced", "established", "expanded", "generated", "implemented",
    "improved", "increased", "launched", "led", "migrated", "optimized",
    "orchestrated", "pioneered", "reduced", "refactored", "scaled", "shipped",
    "spearheaded", "streamlined", "transformed", "won",
}

SOFT_SKILL_TERMS: dict[str, re.Pattern[str]] = {
    "Leadership": re.compile(r"\b(?:leadership|led|mentored|coached|guided|managed\s+team|supervised)\b", re.IGNORECASE),
    "Collaboration": re.compile(r"\b(?:collaborat\w+|teamwork|cross-functional|partnered|pair\s+programming)\b", re.IGNORECASE),
    "Communication": re.compile(r"\b(?:communicat\w+|presented|presentation|stakeholders?|documentation|negotiated)\b", re.IGNORECASE),
    "Problem Solving": re.compile(r"\b(?:problem[- ]solving|troubleshoot\w+|root[- ]cause|debugg\w+|resolved)\b", re.IGNORECASE),
    "Adaptability": re.compile(r"\b(?:adaptab\w+|agile|scrum|fast-paced|flexible|self-starter)\b", re.IGNORECASE),
    "Critical Thinking": re.compile(r"\b(?:critical\s+thinking|analytical|strategic|decision[- ]making|evaluated)\b", re.IGNORECASE),
    "Ownership": re.compile(r"\b(?:ownership|accountab\w+|initiative|proactive|end-to-end|independent\w*)\b", re.IGNORECASE),
    "Time Management": re.compile(r"\b(?:time\s+management|prioritiz\w+|deadline\w*|multitask\w*|organized)\b", re.IGNORECASE),
}

SECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "Summary": re.compile(r"\b(?:summary|objective|profile|about\s+me)\b", re.IGNORECASE),
    "Experience": re.compile(r"\b(?:experience|employment|work\s+history|career)\b", re.IGNORECASE),
    "Education": re.compile(r"\b(?:education|academic|university|college|bachelor|master|ph\.?d)\b", re.IGNORECASE),
    "Skills": re.compile(r"\b(?:skills|technologies|tech\s+stack|competencies)\b", re.IGNORECASE),
    "Projects": re.compile(r"\b(?:projects|certifications|achievements|awards|publications)\b", re.IGNORECASE),
}

METRIC_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?%|\$\s?\d[\d,.]*[kKmMbB]?|\b\d+(?:\.\d+)?x\b|"
    r"\b\d{1,3}(?:,\d{3})+\+?|\b\d+\s*\+\s*(?:users|clients|projects|engineers|microservices|endpoints|requests|hours|days|months|years))",
    re.IGNORECASE,
)

BULLET_LINE_RE = re.compile(r"^\s*(?:[-•*▪◦▸]|\d+[.)])\s+")
FIRST_PERSON_RE = re.compile(r"\b(?:i|me|my|myself)\b", re.IGNORECASE)


def _clamp(val: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, val)), 1)


def _score_impact(text: str, words: list[str]) -> tuple[float, dict[str, Any]]:
    word_set = {w.lower() for w in words}
    matched_verbs = sorted(word_set & ACTION_VERBS)
    metrics = METRIC_RE.findall(text)

    verb_pts = min(len(matched_verbs) / 8.0, 1.0) * 40.0
    metric_pts = min(len(metrics) / 6.0, 1.0) * 45.0

    # Bonus for outcome-oriented phrases (e.g., "reduced latency by", "increased revenue")
    outcome_hits = len(
        re.findall(
            r"\b(?:reduced|increased|improved|decreased|saved|boosted|cut|grew|accelerated)\b[^.\n]{0,40}\d",
            text,
            re.IGNORECASE,
        )
    )
    outcome_pts = min(outcome_hits / 3.0, 1.0) * 15.0

    score = _clamp(verb_pts + metric_pts + outcome_pts)
    return score, {
        "action_verbs_found": matched_verbs[:12],
        "action_verb_count": len(matched_verbs),
        "quantified_metrics": metrics[:12],
        "metric_count": len(metrics),
        "outcome_phrases": outcome_hits,
    }


def _score_brevity(lines: list[str], words: list[str], text: str) -> tuple[float, dict[str, Any]]:
    word_count = len(words)
    # Ideal resume length: 300 - 750 words
    if 300 <= word_count <= 750:
        length_pts = 55.0
    elif 180 <= word_count < 300:
        length_pts = 30.0 + ((word_count - 180) / 120.0) * 25.0
    elif 750 < word_count <= 1100:
        length_pts = 55.0 - ((word_count - 750) / 350.0) * 25.0
    elif word_count < 180:
        length_pts = max(8.0, (word_count / 180.0) * 30.0)
    else:
        length_pts = max(10.0, 30.0 - ((word_count - 1100) / 800.0) * 20.0)

    # Bullet usage & concise average sentence length
    bullet_lines = sum(1 for ln in lines if BULLET_LINE_RE.match(ln))
    bullet_pts = min(bullet_lines / 8.0, 1.0) * 20.0

    sentences = [s.strip() for s in re.split(r"[.!?\n]+", text) if len(s.strip().split()) >= 4]
    avg_words = (sum(len(s.split()) for s in sentences) / len(sentences)) if sentences else float(word_count)
    if 8 <= avg_words <= 22:
        concise_pts = 25.0
    elif 5 <= avg_words < 8 or 22 < avg_words <= 30:
        concise_pts = 18.0
    else:
        concise_pts = 10.0

    score = _clamp(length_pts + bullet_pts + concise_pts)
    return score, {
        "word_count": word_count,
        "line_count": len(lines),
        "bullet_count": bullet_lines,
        "avg_sentence_words": round(avg_words, 1),
    }


def _score_style(
    text: str,
    lines: list[str],
    parsed: dict[str, Any],
) -> tuple[float, dict[str, Any]]:
    sections_found = [name for name, pat in SECTION_PATTERNS.items() if pat.search(text)]
    section_pts = (len(sections_found) / len(SECTION_PATTERNS)) * 35.0

    # Contact completeness
    contact_pts = 0.0
    if parsed.get("extracted_name") and parsed["extracted_name"] != "Unknown Candidate":
        contact_pts += 7.0
    if parsed.get("extracted_email"):
        contact_pts += 7.0
    if parsed.get("extracted_phone"):
        contact_pts += 6.0

    # Technical skill coverage against the 24-skill vocabulary (10+ skills = full points)
    skill_count = len(parsed.get("skills", []))
    skill_pts = min(skill_count / 10.0, 1.0) * 25.0

    # Formatting hygiene: avoid excessive first-person pronouns & shouting lines
    first_person_hits = len(FIRST_PERSON_RE.findall(text))
    pronoun_penalty = min(first_person_hits * 2.5, 10.0)
    upper_lines = sum(1 for ln in lines if len(ln) > 25 and ln.isupper())
    caps_penalty = min(upper_lines * 2.0, 6.0)
    hygiene_pts = max(0.0, 20.0 - pronoun_penalty - caps_penalty)

    score = _clamp(section_pts + contact_pts + skill_pts + hygiene_pts)
    return score, {
        "sections_found": sections_found,
        "sections_missing": [name for name in SECTION_PATTERNS if name not in sections_found],
        "first_person_count": first_person_hits,
        "technical_skill_count": skill_count,
        "contact_complete": bool(parsed.get("extracted_email") and parsed.get("extracted_phone")),
    }


def _score_soft_skills(text: str) -> tuple[float, dict[str, Any]]:
    matched = [label for label, pat in SOFT_SKILL_TERMS.items() if pat.search(text)]
    # Full score around 6+ distinct soft-skill dimensions demonstrated
    ratio = min(len(matched) / 6.0, 1.0)
    base = ratio * 85.0

    # Slight boost for breadth beyond 6 dimensions
    bonus = 15.0 if len(matched) >= 6 else (len(matched) / 6.0) * 15.0
    score = _clamp(base + bonus)
    return score, {
        "soft_skills_found": matched,
        "soft_skills_missing": [label for label in SOFT_SKILL_TERMS if label not in matched],
        "matched_count": len(matched),
        "total_categories": len(SOFT_SKILL_TERMS),
    }


def classify_tier(overall_score: float) -> str:
    if overall_score >= 80:
        return "Strong Match"
    if overall_score >= 65:
        return "Qualified"
    if overall_score >= 50:
        return "Developing"
    return "Needs Review"


def _build_recommendations(
    impact_info: dict[str, Any],
    brevity_info: dict[str, Any],
    style_info: dict[str, Any],
    soft_info: dict[str, Any],
    parsed: dict[str, Any],
) -> list[str]:
    tips: list[str] = []
    if impact_info["metric_count"] < 3:
        tips.append("Add quantified impact metrics (percentages, revenue, latency, or user scale) to key achievements.")
    if impact_info["action_verb_count"] < 4:
        tips.append("Open bullet points with stronger action verbs such as Architected, Automated, Optimized, or Led.")
    if brevity_info["word_count"] < 250:
        tips.append("Resume is quite brief; expand project outcomes and technical depth to 300–750 words.")
    elif brevity_info["word_count"] > 850:
        tips.append("Trim verbose descriptions toward 300–750 concise words focused on recent impact.")
    if brevity_info["bullet_count"] < 4:
        tips.append("Use structured bullet points to improve scannability for recruiters.")
    if style_info["sections_missing"]:
        tips.append(f"Consider adding clearly labeled section(s): {', '.join(style_info['sections_missing'])}.")
    if not parsed.get("extracted_email") or not parsed.get("extracted_phone"):
        tips.append("Ensure both a valid email address and phone number appear at the top of the resume.")
    if style_info["first_person_count"] > 2:
        tips.append("Avoid first-person pronouns (I, my, me); use direct resume phrasing.")
    if soft_info["matched_count"] < 3:
        tips.append("Highlight collaboration, leadership, communication, and problem-solving examples.")
    if not tips:
        tips.append("Well-balanced, impact-focused resume ready for HR shortlist review.")
    return tips


def score_resume(text: str, parsed: dict[str, Any]) -> dict[str, Any]:
    """Compute dimension scores, overall talent score, tier, details, and recommendations."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    words = re.findall(r"[A-Za-z0-9+#./-]+", text)

    impact, impact_info = _score_impact(text, words)
    brevity, brevity_info = _score_brevity(lines, words, text)
    style, style_info = _score_style(text, lines, parsed)
    soft_skills, soft_info = _score_soft_skills(text)

    overall = round(
        WEIGHTS["impact"] * impact
        + WEIGHTS["brevity"] * brevity
        + WEIGHTS["style"] * style
        + WEIGHTS["soft_skills"] * soft_skills,
        1,
    )
    tier = classify_tier(overall)
    recommendations = _build_recommendations(impact_info, brevity_info, style_info, soft_info, parsed)

    return {
        "impact_score": impact,
        "brevity_score": brevity,
        "style_score": style,
        "soft_skills_score": soft_skills,
        "overall_score": overall,
        "tier": tier,
        "score_details": {
            "weights": WEIGHTS,
            "impact": impact_info,
            "brevity": brevity_info,
            "style": style_info,
            "soft_skills": soft_info,
        },
        "recommendations": recommendations,
    }
