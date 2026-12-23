"""Regex-based NLP engine for extracting candidate identity, contacts, and 24 technical skills."""

from __future__ import annotations

import re
from typing import Any

# Exactly 24 canonical technical skills with precision-tuned regex patterns.
SKILL_PATTERNS: dict[str, re.Pattern[str]] = {
    "Python": re.compile(r"\bpython\b", re.IGNORECASE),
    "Java": re.compile(r"\bjava\b(?!script)", re.IGNORECASE),
    "JavaScript": re.compile(r"\b(?:javascript|ecmascript)\b", re.IGNORECASE),
    "TypeScript": re.compile(r"\btypescript\b", re.IGNORECASE),
    "C++": re.compile(r"(?<!\w)c\+\+(?!\w)", re.IGNORECASE),
    "SQL": re.compile(r"\bsql\b", re.IGNORECASE),
    "Flask": re.compile(r"\bflask\b", re.IGNORECASE),
    "Django": re.compile(r"\bdjango\b", re.IGNORECASE),
    "React": re.compile(r"\breact(?:\.?js)?\b", re.IGNORECASE),
    "Node.js": re.compile(r"\bnode\.?js\b", re.IGNORECASE),
    "HTML": re.compile(r"\bhtml5?\b", re.IGNORECASE),
    "CSS": re.compile(r"\bcss3?\b", re.IGNORECASE),
    "AWS": re.compile(r"\b(?:aws|amazon\s+web\s+services)\b", re.IGNORECASE),
    "Docker": re.compile(r"\bdocker\b", re.IGNORECASE),
    "Kubernetes": re.compile(r"\b(?:kubernetes|k8s)\b", re.IGNORECASE),
    "Git": re.compile(r"\bgit\b(?!hub|lab)", re.IGNORECASE),
    "Linux": re.compile(r"\blinux\b", re.IGNORECASE),
    "REST API": re.compile(r"\brest(?:ful)?\s*apis?\b", re.IGNORECASE),
    "Machine Learning": re.compile(r"\b(?:machine\s+learning|ml)\b", re.IGNORECASE),
    "Data Analysis": re.compile(r"\bdata\s+anal(?:ysis|ytics)\b", re.IGNORECASE),
    "Pandas": re.compile(r"\bpandas\b", re.IGNORECASE),
    "TensorFlow": re.compile(r"\btensorflow\b", re.IGNORECASE),
    "PostgreSQL": re.compile(r"\bpostgres(?:ql)?\b", re.IGNORECASE),
    "CI/CD": re.compile(r"\bci\s*/\s*cd\b", re.IGNORECASE),
}

# Sanity check at import time to guarantee exact 24-skill vocabulary.
assert len(SKILL_PATTERNS) == 24, f"Expected 24 skills, got {len(SKILL_PATTERNS)}"
SKILL_VOCABULARY: list[str] = list(SKILL_PATTERNS.keys())

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?\d{1,3}[\s.\-]?)?(?:\(\d{2,5}\)|\d{2,5})[\s.\-]?\d{3,5}(?:[\s.\-]?\d{3,5})?(?!\d)"
)
EXPERIENCE_YEARS_RE = re.compile(
    r"\b(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:experience|exp)\b",
    re.IGNORECASE,
)

EDUCATION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PhD / Doctorate", re.compile(r"\b(?:ph\.?d\.?|doctor(?:ate)?\s+of\s+philosophy)\b", re.IGNORECASE)),
    ("Master's Degree", re.compile(r"\b(?:m\.?s\.?|m\.?sc\.?|m\.?tech\.?|m\.?e\.?|mba|master(?:'s)?)\b", re.IGNORECASE)),
    ("Bachelor's Degree", re.compile(r"\b(?:b\.?s\.?|b\.?sc\.?|b\.?tech\.?|b\.?e\.?|b\.?a\.?|bachelor(?:'s)?)\b", re.IGNORECASE)),
    ("Associate / Diploma", re.compile(r"\b(?:associate(?:'s)?\s+degree|diploma\s+in)\b", re.IGNORECASE)),
]

NON_NAME_WORDS = {
    "resume", "curriculum", "vitae", "cv", "profile", "summary", "objective",
    "contact", "email", "phone", "address", "skills", "experience", "education",
    "projects", "certifications", "engineer", "developer", "analyst", "manager",
    "architect", "consultant", "specialist", "scientist", "intern", "senior",
    "junior", "lead", "software", "full", "stack", "data", "cloud", "linkedin",
    "github", "portfolio", "page",
}


def extract_email(text: str) -> str | None:
    match = EMAIL_RE.search(text)
    return match.group(0).lower() if match else None


def extract_phone(text: str) -> str | None:
    for match in PHONE_RE.finditer(text):
        candidate = match.group(0).strip()
        digits = re.sub(r"\D", "", candidate)
        # Filter out year ranges like 2019-2023 or overly short/long numbers
        if 10 <= len(digits) <= 13:
            if re.fullmatch(r"(19|20)\d{2}[\s.\-]+(19|20)\d{2}", candidate):
                continue
            return candidate
    return None


def _looks_like_name(line: str) -> bool:
    cleaned = re.sub(r"\s+", " ", line).strip(" |-–—•:,")
    if not cleaned or len(cleaned) < 3 or len(cleaned) > 50:
        return False
    if any(ch.isdigit() for ch in cleaned) or "@" in cleaned or "http" in cleaned.lower():
        return False
    if "," in cleaned or "/" in cleaned:
        return False
    words = cleaned.split()
    if not (2 <= len(words) <= 4):
        return False
    lowered = {w.lower().strip(".") for w in words}
    if lowered & NON_NAME_WORDS:
        return False
    alpha_words = [w for w in words if re.fullmatch(r"[A-Za-z][A-Za-z.'\-]*", w)]
    if len(alpha_words) != len(words):
        return False
    # Expect Title Case or UPPERCASE name tokens
    return all(w[0].isupper() for w in words)


def extract_name(text: str, email: str | None = None, filename: str | None = None) -> str:
    """Heuristically extract candidate name from top lines, falling back to email or filename."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:8]:
        # Strip inline separator if e.g. "Jane Doe | Software Engineer"
        left_segment = re.split(r"\s*[|•]\s*|\s+[–—]\s+", line, maxsplit=1)[0].strip()
        if _looks_like_name(left_segment):
            return left_segment.title() if left_segment.isupper() else left_segment

    if email:
        local = email.split("@", 1)[0]
        tokens = [t for t in re.split(r"[._\-+\d]+", local) if len(t) >= 2]
        if 2 <= len(tokens) <= 3:
            return " ".join(t.capitalize() for t in tokens)
        if tokens:
            return tokens[0].capitalize()

    if filename:
        stem = re.sub(r"\.(pdf|docx|txt)$", "", filename, flags=re.IGNORECASE)
        stem = re.sub(r"(?i)\b(resume|cv|final|updated|v\d+)\b", "", stem)
        cleaned = re.sub(r"[_\-]+", " ", stem).strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        if cleaned:
            return cleaned.title()[:50]

    return "Unknown Candidate"


def extract_skills(text: str) -> list[str]:
    """Identify technical skills matching the 24-skill TalentAI vocabulary."""
    found: list[str] = []
    for skill, pattern in SKILL_PATTERNS.items():
        if pattern.search(text):
            found.append(skill)
    return found


def extract_education(text: str) -> list[str]:
    degrees: list[str] = []
    for label, pattern in EDUCATION_PATTERNS:
        if pattern.search(text):
            degrees.append(label)
    return degrees


def extract_experience_years(text: str) -> float | None:
    values = [float(m.group(1)) for m in EXPERIENCE_YEARS_RE.finditer(text)]
    if not values:
        return None
    reasonable = [v for v in values if 0 < v <= 45]
    return max(reasonable) if reasonable else None


def parse_resume(text: str, filename: str | None = None) -> dict[str, Any]:
    """Run the full regex NLP extraction pass on resume text."""
    email = extract_email(text)
    phone = extract_phone(text)
    name = extract_name(text, email=email, filename=filename)
    skills = extract_skills(text)
    education = extract_education(text)
    experience_years = extract_experience_years(text)

    return {
        "extracted_name": name,
        "extracted_email": email,
        "extracted_phone": phone,
        "skills": skills,
        "skill_count": len(skills),
        "education": education,
        "experience_years": experience_years,
        "vocabulary_size": len(SKILL_VOCABULARY),
    }
