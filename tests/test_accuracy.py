"""Extraction accuracy tests across PDF, DOCX, TXT and the 24-skill regex NLP engine."""

from __future__ import annotations

from pathlib import Path

from services.extractor import extract_text
from services.parser import SKILL_VOCABULARY, parse_resume


def test_vocabulary_has_exact_24_skills():
    assert len(SKILL_VOCABULARY) == 24
    assert len(set(SKILL_VOCABULARY)) == 24


def test_txt_extraction_and_parsing_accuracy(sample_resume_dir: Path):
    text, ext = extract_text(sample_resume_dir / "maya_lin_senior_backend.txt")
    assert ext == "txt"
    parsed = parse_resume(text, filename="maya_lin_senior_backend.txt")

    assert parsed["extracted_name"] == "Maya Lin"
    assert parsed["extracted_email"] == "maya.lin@cloudmail.io"
    assert parsed["extracted_phone"] == "+1 (415) 555-0192"
    assert "Master's Degree" in parsed["education"]
    assert parsed["experience_years"] == 6.0

    expected_skills = {
        "Python", "SQL", "Flask", "AWS", "Docker", "Kubernetes", "Git", "Linux",
        "REST API", "Data Analysis", "Pandas", "PostgreSQL", "CI/CD", "React",
        "TypeScript", "HTML", "CSS", "Machine Learning", "TensorFlow",
    }
    found = set(parsed["skills"])
    recall = len(found & expected_skills) / len(expected_skills)
    precision = len(found & expected_skills) / len(found)
    assert recall == 1.0, f"Missed skills: {expected_skills - found}"
    assert precision == 1.0, f"Unexpected false positives: {found - expected_skills}"


def test_docx_extraction_and_parsing_accuracy(sample_resume_dir: Path):
    text, ext = extract_text(sample_resume_dir / "arjun_mehta_ml_engineer.docx")
    assert ext == "docx"
    parsed = parse_resume(text, filename="arjun_mehta_ml_engineer.docx")

    assert parsed["extracted_name"] == "Arjun Mehta"
    assert parsed["extracted_email"] == "arjun.mehta@datadev.org"
    assert parsed["extracted_phone"] == "+91 98765 43210"
    assert "Bachelor's Degree" in parsed["education"]
    assert parsed["experience_years"] == 4.0

    expected_skills = {
        "Python", "Machine Learning", "Data Analysis", "Pandas", "TensorFlow",
        "SQL", "PostgreSQL", "Flask", "Django", "AWS", "Docker", "Git", "Linux", "REST API",
    }
    assert set(parsed["skills"]) == expected_skills


def test_pdf_extraction_and_parsing_accuracy(sample_resume_dir: Path):
    text, ext = extract_text(sample_resume_dir / "claire_dupont_fullstack.pdf")
    assert ext == "pdf"
    parsed = parse_resume(text, filename="claire_dupont_fullstack.pdf")

    assert parsed["extracted_name"] == "Claire Dupont"
    assert parsed["extracted_email"] == "claire.dupont@webforge.dev"
    assert parsed["extracted_phone"] == "(212) 555-0148"
    assert "Bachelor's Degree" in parsed["education"]
    assert parsed["experience_years"] == 5.0

    expected_skills = {
        "Java", "JavaScript", "TypeScript", "C++", "SQL", "React", "Node.js",
        "HTML", "CSS", "Docker", "Git", "Linux", "REST API", "PostgreSQL", "CI/CD",
    }
    assert set(parsed["skills"]) == expected_skills


def test_regex_boundary_precision_no_false_positives():
    tricky_text = """
    Alex Morgan
    alex@example.com
    Experienced writer working with JavaScript developers on GitHub and GitLab pages.
    Built a RESTful API using Node.js, C++, and PostgreSQL.
    """
    parsed = parse_resume(tricky_text)
    skills = set(parsed["skills"])
    assert "JavaScript" in skills
    assert "Java" not in skills  # negative lookahead prevents matching JavaScript
    assert "Git" not in skills   # negative lookahead prevents matching GitHub/GitLab
    assert "REST API" in skills
    assert "Node.js" in skills
    assert "C++" in skills
    assert "PostgreSQL" in skills
    assert "SQL" not in skills   # PostgreSQL must not falsely trigger standalone SQL


def test_docx_table_extraction(tmp_path: Path):
    from docx import Document

    doc_path = tmp_path / "table_resume.docx"
    doc = Document()
    doc.add_paragraph("Elena Rostova")
    doc.add_paragraph("elena.rostova@mail.io | +1 650-555-0100")
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Backend Skills"
    table.rows[0].cells[1].text = "Python, Flask, Kubernetes, AWS"
    doc.save(str(doc_path))

    text, _ = extract_text(doc_path)
    parsed = parse_resume(text)
    assert {"Python", "Flask", "Kubernetes", "AWS"}.issubset(set(parsed["skills"]))
