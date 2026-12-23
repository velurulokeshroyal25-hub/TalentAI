"""
TalentAI - Automated Event-Driven Resume Parsing, Scoring & Talent Pipeline
Single-file Flask backend supporting AWS (DynamoDB + SNS via IAM) and Local Demo Mode.
"""

import csv
import io
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from docx import Document
from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from PyPDF2 import PdfReader
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

# ---------------------------------------------------------------------------
# Configuration & Logging
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
DEMO_DATA_PATH = INSTANCE_DIR / "demo_data.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("TalentAI")

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "talentai-dev-secret-change-in-prod")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB upload limit

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt"}

# Non-secret AWS configuration from environment variables
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
DYNAMODB_USERS_TABLE = os.environ.get("DYNAMODB_USERS_TABLE", "TalentAI_Users")
DYNAMODB_CANDIDATES_TABLE = os.environ.get(
    "DYNAMODB_CANDIDATES_TABLE", "TalentAI_Candidates"
)
DYNAMODB_ACTIVITY_TABLE = os.environ.get(
    "DYNAMODB_ACTIVITY_TABLE", "TalentAI_ActivityLogs"
)
SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")
FORCE_LOCAL_DEMO = os.environ.get("TALENTAI_LOCAL_DEMO", "auto").lower()

# ---------------------------------------------------------------------------
# 24-Skill Technical Vocabulary & Scoring Lexicons
# ---------------------------------------------------------------------------

SKILL_VOCABULARY = [
    "Python",
    "Java",
    "JavaScript",
    "TypeScript",
    "SQL",
    "AWS",
    "Docker",
    "Kubernetes",
    "React",
    "Node.js",
    "Flask",
    "Django",
    "Machine Learning",
    "Data Analysis",
    "Git",
    "Linux",
    "REST API",
    "HTML",
    "CSS",
    "C++",
    "Terraform",
    "CI/CD",
    "DynamoDB",
    "PostgreSQL",
]

IMPACT_VERBS = [
    "achieved",
    "accelerated",
    "architected",
    "automated",
    "built",
    "created",
    "decreased",
    "delivered",
    "deployed",
    "designed",
    "developed",
    "engineered",
    "enhanced",
    "established",
    "generated",
    "grew",
    "implemented",
    "improved",
    "increased",
    "launched",
    "led",
    "managed",
    "migrated",
    "optimized",
    "reduced",
    "scaled",
    "spearheaded",
    "streamlined",
]

SOFT_SKILLS_LEXICON = [
    "agile",
    "collaboration",
    "collaborative",
    "communication",
    "cross-functional",
    "critical thinking",
    "leadership",
    "mentoring",
    "mentored",
    "ownership",
    "presentation",
    "problem solving",
    "problem-solving",
    "scrum",
    "stakeholder",
    "teamwork",
    "time management",
    "adaptability",
    "initiative",
]

STYLE_SECTIONS = [
    "summary",
    "objective",
    "experience",
    "work history",
    "employment",
    "education",
    "skills",
    "projects",
    "certifications",
    "achievements",
]

VALID_STATUSES = ["New", "In Review", "Shortlisted", "Interviewing", "Rejected"]

# ---------------------------------------------------------------------------
# Storage & AWS Client Layer (DynamoDB + SNS with Local Demo Fallback)
# ---------------------------------------------------------------------------


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _detect_aws_mode() -> bool:
    """Determine whether to use AWS DynamoDB or Local Demo JSON storage."""
    if FORCE_LOCAL_DEMO in ("1", "true", "yes", "local"):
        return False
    if FORCE_LOCAL_DEMO in ("0", "false", "no", "aws"):
        return True
    # Auto mode: use AWS only if credentials are resolvable AND table exists
    try:
        session_boto = boto3.Session(region_name=AWS_REGION)
        creds = session_boto.get_credentials()
        if creds is None:
            return False
        ddb = session_boto.client("dynamodb", region_name=AWS_REGION)
        ddb.describe_table(TableName=DYNAMODB_CANDIDATES_TABLE)
        return True
    except (NoCredentialsError, ClientError, BotoCoreError, Exception) as exc:
        logger.info("AWS auto-detection fell back to Local Demo Mode: %s", exc)
        return False


USE_AWS = _detect_aws_mode()
logger.info(
    "TalentAI initialized in %s mode (Region: %s)",
    "AWS" if USE_AWS else "LOCAL DEMO",
    AWS_REGION,
)


def _get_dynamodb_resource():
    return boto3.resource("dynamodb", region_name=AWS_REGION)


def _get_sns_client():
    return boto3.client("sns", region_name=AWS_REGION)


def _seed_demo_data() -> dict:
    """Create realistic initial TalentAI dataset for Local Demo Mode."""
    now = utc_now_iso()
    admin_id = "usr-admin-001"
    user_id = "usr-recruiter-001"

    users = [
        {
            "user_id": admin_id,
            "email": "admin@talentai.io",
            "name": "Elena Vance (HR Admin)",
            "role": "admin",
            "password_hash": generate_password_hash(os.urandom(24).hex()),
            "created_at": now,
        },
        {
            "user_id": user_id,
            "email": "recruiter@talentai.io",
            "name": "Marcus Chen (Recruiter)",
            "role": "user",
            "password_hash": generate_password_hash(os.urandom(24).hex()),
            "created_at": now,
        },
    ]

    candidates = [
        {
            "candidate_id": "cand-1001",
            "uploaded_by": admin_id,
            "uploader_name": "Elena Vance (HR Admin)",
            "candidate_name": "Priya Sharma",
            "email": "priya.sharma@cloudmail.dev",
            "phone": "+1 (415) 890-3412",
            "job_role": "Senior Cloud Engineer",
            "filename": "Priya_Sharma_Resume.pdf",
            "file_type": "pdf",
            "skills": [
                "Python",
                "AWS",
                "Docker",
                "Kubernetes",
                "Terraform",
                "DynamoDB",
                "CI/CD",
                "Linux",
                "Flask",
                "Git",
            ],
            "scores": {
                "impact": 91,
                "brevity": 88,
                "style": 92,
                "soft_skills": 85,
                "overall": 89,
            },
            "feedback": [
                "Strong quantifiable impact metrics and action verbs.",
                "Well-structured sections with complete contact information.",
                "Broad cloud-native skill coverage (10/24 tracked skills).",
            ],
            "status": "Shortlisted",
            "word_count": 430,
            "raw_text_preview": "Priya Sharma | Senior Cloud Engineer | Architected serverless AWS pipelines using Python, DynamoDB, Terraform, and Kubernetes, reducing deployment latency by 42%.",
            "created_at": now,
            "updated_at": now,
        },
        {
            "candidate_id": "cand-1002",
            "uploaded_by": user_id,
            "uploader_name": "Marcus Chen (Recruiter)",
            "candidate_name": "David Morales",
            "email": "dmorales@fullstack.io",
            "phone": "(512) 443-9921",
            "job_role": "Full-Stack Developer",
            "filename": "David_Morales_CV.docx",
            "file_type": "docx",
            "skills": [
                "JavaScript",
                "TypeScript",
                "React",
                "Node.js",
                "Python",
                "PostgreSQL",
                "HTML",
                "CSS",
                "REST API",
                "Git",
            ],
            "scores": {
                "impact": 82,
                "brevity": 84,
                "style": 86,
                "soft_skills": 80,
                "overall": 83,
            },
            "feedback": [
                "Solid full-stack skill match (10/24 tracked skills).",
                "Concise length within optimal screening range.",
            ],
            "status": "Interviewing",
            "word_count": 395,
            "raw_text_preview": "David Morales | Full-Stack Developer | Built responsive React and TypeScript applications backed by Node.js and PostgreSQL REST APIs, improving conversion by 18%.",
            "created_at": now,
            "updated_at": now,
        },
        {
            "candidate_id": "cand-1003",
            "uploaded_by": user_id,
            "uploader_name": "Marcus Chen (Recruiter)",
            "candidate_name": "Aisha Patel",
            "email": "aisha.patel@mlworks.ai",
            "phone": "+1-646-712-5504",
            "job_role": "Data & ML Engineer",
            "filename": "Aisha_Patel_Resume.txt",
            "file_type": "txt",
            "skills": [
                "Python",
                "Machine Learning",
                "Data Analysis",
                "SQL",
                "AWS",
                "Docker",
                "Flask",
            ],
            "scores": {
                "impact": 78,
                "brevity": 76,
                "style": 80,
                "soft_skills": 74,
                "overall": 77,
            },
            "feedback": [
                "Good ML and data engineering foundation (7/24 tracked skills).",
                "Add more leadership or cross-functional collaboration examples.",
            ],
            "status": "In Review",
            "word_count": 310,
            "raw_text_preview": "Aisha Patel | Data & ML Engineer | Developed predictive churn models in Python and SQL, deployed via Flask and Docker on AWS.",
            "created_at": now,
            "updated_at": now,
        },
    ]

    activity_logs = [
        {
            "log_id": "log-0001",
            "event_type": "RESUME_UPLOADED_AND_SCORED",
            "actor_email": "admin@talentai.io",
            "actor_role": "admin",
            "candidate_id": "cand-1001",
            "summary": "Parsed Priya Sharma (PDF) -> Score 89/100 (Shortlisted)",
            "sns_status": "SIMULATED_LOCAL",
            "sns_message_id": "local-sns-1001",
            "timestamp": now,
        },
        {
            "log_id": "log-0002",
            "event_type": "HIGH_TALENT_CANDIDATE_ALERT",
            "actor_email": "admin@talentai.io",
            "actor_role": "admin",
            "candidate_id": "cand-1001",
            "summary": "High-talent alert: Priya Sharma scored 89/100 for Senior Cloud Engineer",
            "sns_status": "SIMULATED_LOCAL",
            "sns_message_id": "local-sns-1002",
            "timestamp": now,
        },
        {
            "log_id": "log-0003",
            "event_type": "CANDIDATE_STATUS_UPDATED",
            "actor_email": "recruiter@talentai.io",
            "actor_role": "user",
            "candidate_id": "cand-1002",
            "summary": "David Morales parsed and scored 83/100 for Full-Stack Developer",
            "sns_status": "SIMULATED_LOCAL",
            "sns_message_id": "local-sns-1003",
            "timestamp": now,
        },
    ]

    return {
        "users": users,
        "candidates": candidates,
        "activity_logs": activity_logs,
    }


def _load_local_db() -> dict:
    if not DEMO_DATA_PATH.exists():
        data = _seed_demo_data()
        _save_local_db(data)
        return data
    with open(DEMO_DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_local_db(data: dict) -> None:
    with open(DEMO_DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# Ensure demo_data.json exists on startup in local mode
if not USE_AWS and not DEMO_DATA_PATH.exists():
    _save_local_db(_seed_demo_data())


# ---------------------------------------------------------------------------
# Repository Helpers (Unified AWS DynamoDB + Local Demo JSON)
# ---------------------------------------------------------------------------


def db_get_user_by_email(email: str):
    email_norm = email.strip().lower()
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_USERS_TABLE)
        resp = table.scan(
            FilterExpression="email = :e", ExpressionAttributeValues={":e": email_norm}
        )
        items = resp.get("Items", [])
        return items[0] if items else None
    db = _load_local_db()
    for user in db["users"]:
        if user["email"].lower() == email_norm:
            return user
    return None


def db_create_user(user: dict) -> dict:
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_USERS_TABLE)
        table.put_item(Item=user)
        return user
    db = _load_local_db()
    db["users"].append(user)
    _save_local_db(db)
    return user


def db_list_candidates() -> list:
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_CANDIDATES_TABLE)
        resp = table.scan()
        items = resp.get("Items", [])
        return sorted(items, key=lambda x: x.get("created_at", ""), reverse=True)
    db = _load_local_db()
    return sorted(
        db["candidates"], key=lambda x: x.get("created_at", ""), reverse=True
    )


def db_get_candidate(candidate_id: str):
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_CANDIDATES_TABLE)
        resp = table.get_item(Key={"candidate_id": candidate_id})
        return resp.get("Item")
    db = _load_local_db()
    for c in db["candidates"]:
        if c["candidate_id"] == candidate_id:
            return c
    return None


def db_save_candidate(candidate: dict) -> dict:
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_CANDIDATES_TABLE)
        table.put_item(Item=candidate)
        return candidate
    db = _load_local_db()
    db["candidates"] = [
        c for c in db["candidates"] if c["candidate_id"] != candidate["candidate_id"]
    ]
    db["candidates"].insert(0, candidate)
    _save_local_db(db)
    return candidate


def db_delete_candidate(candidate_id: str) -> bool:
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_CANDIDATES_TABLE)
        table.delete_item(Key={"candidate_id": candidate_id})
        return True
    db = _load_local_db()
    before = len(db["candidates"])
    db["candidates"] = [
        c for c in db["candidates"] if c["candidate_id"] != candidate_id
    ]
    _save_local_db(db)
    return len(db["candidates"]) < before


def db_list_activity_logs() -> list:
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_ACTIVITY_TABLE)
        resp = table.scan()
        items = resp.get("Items", [])
        return sorted(items, key=lambda x: x.get("timestamp", ""), reverse=True)
    db = _load_local_db()
    return sorted(
        db["activity_logs"], key=lambda x: x.get("timestamp", ""), reverse=True
    )


def db_add_activity_log(entry: dict) -> dict:
    if USE_AWS:
        table = _get_dynamodb_resource().Table(DYNAMODB_ACTIVITY_TABLE)
        table.put_item(Item=entry)
        return entry
    db = _load_local_db()
    db["activity_logs"].insert(0, entry)
    db["activity_logs"] = db["activity_logs"][:200]
    _save_local_db(db)
    return entry


# ---------------------------------------------------------------------------
# Event-Driven Amazon SNS Notification Publisher
# ---------------------------------------------------------------------------


def publish_sns_event(
    event_type: str,
    subject: str,
    summary: str,
    actor: dict,
    candidate_id: str = "",
    payload: dict | None = None,
) -> dict:
    """Publish event to Amazon SNS in AWS mode, or simulate and log locally."""
    sns_status = "SIMULATED_LOCAL"
    sns_message_id = f"local-sns-{uuid.uuid4().hex[:10]}"

    message_body = {
        "event_type": event_type,
        "summary": summary,
        "candidate_id": candidate_id,
        "actor_email": actor.get("email", "system"),
        "timestamp": utc_now_iso(),
        "details": payload or {},
    }

    if USE_AWS and SNS_TOPIC_ARN:
        try:
            sns = _get_sns_client()
            resp = sns.publish(
                TopicArn=SNS_TOPIC_ARN,
                Subject=subject[:100],
                Message=json.dumps(message_body, indent=2),
            )
            sns_status = "PUBLISHED_AWS_SNS"
            sns_message_id = resp.get("MessageId", sns_message_id)
        except (ClientError, BotoCoreError, NoCredentialsError) as exc:
            logger.warning("SNS publish failed, recording fallback log: %s", exc)
            sns_status = f"SNS_ERROR: {type(exc).__name__}"
    else:
        logger.info("[SNS SIMULATED] %s | %s", event_type, summary)

    log_entry = {
        "log_id": f"log-{uuid.uuid4().hex[:8]}",
        "event_type": event_type,
        "actor_email": actor.get("email", "system"),
        "actor_role": actor.get("role", "user"),
        "candidate_id": candidate_id,
        "summary": summary,
        "sns_status": sns_status,
        "sns_message_id": sns_message_id,
        "timestamp": utc_now_iso(),
    }
    db_add_activity_log(log_entry)
    return log_entry


# ---------------------------------------------------------------------------
# Multi-Format Resume Extraction, Regex NLP & Multi-Dimensional Scoring
# ---------------------------------------------------------------------------


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_text_from_upload(file_storage) -> tuple[str, str]:
    """Extract plain text from PDF, DOCX, or TXT file."""
    filename = secure_filename(file_storage.filename or "resume.txt")
    ext = filename.rsplit(".", 1)[1].lower() if "." in filename else "txt"
    raw_bytes = file_storage.read()

    if ext == "pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip(), "pdf"

    if ext == "docx":
        doc = Document(io.BytesIO(raw_bytes))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    paragraphs.append(row_text)
        return "\n".join(paragraphs).strip(), "docx"

    return raw_bytes.decode("utf-8", errors="replace").strip(), "txt"


def parse_resume_nlp(text: str, fallback_filename: str = "") -> dict:
    """Regex-based NLP engine for name, email, phone, and 24-skill extraction."""
    email_match = re.search(
        r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", text
    )
    email = email_match.group(0) if email_match else "Not detected"

    phone_match = re.search(
        r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}", text
    )
    phone = phone_match.group(0).strip() if phone_match else "Not detected"

    # Candidate name heuristic from top lines
    name = ""
    skip_tokens = {
        "resume",
        "curriculum vitae",
        "cv",
        "profile",
        "summary",
        "contact",
        "experience",
        "education",
        "skills",
    }
    for line in text.splitlines()[:10]:
        clean = re.sub(r"[^a-zA-Z\s.'-]", " ", line).strip()
        clean = re.sub(r"\s+", " ", clean)
        if not clean:
            continue
        lower = clean.lower()
        if any(tok in lower for tok in skip_tokens):
            continue
        if "@" in line or "http" in lower or re.search(r"\d{4,}", line):
            continue
        words = clean.split()
        if 2 <= len(words) <= 4 and all(len(w) >= 2 for w in words):
            name = " ".join(w.capitalize() for w in words)
            break

    if not name:
        if email != "Not detected":
            local_part = email.split("@")[0]
            parts = re.split(r"[._-]+", local_part)
            name = " ".join(p.capitalize() for p in parts if p) or "Unnamed Candidate"
        elif fallback_filename:
            stem = Path(fallback_filename).stem
            name = re.sub(r"[_-]+", " ", stem).title()
        else:
            name = "Unnamed Candidate"

    # 24-skill vocabulary matching
    extracted_skills = []
    for skill in SKILL_VOCABULARY:
        escaped = re.escape(skill)
        if skill in ("C++", "Node.js", "CI/CD", "REST API"):
            pattern = rf"(?i)(?<![a-z0-9]){escaped}(?![a-z0-9])"
        else:
            pattern = rf"(?i)\b{escaped}\b"
        if re.search(pattern, text):
            extracted_skills.append(skill)

    return {
        "candidate_name": name,
        "email": email,
        "phone": phone,
        "skills": extracted_skills,
    }


def score_resume(text: str, parsed: dict) -> tuple[dict, list[str], int]:
    """
    Multi-dimensional scoring model:
    - Impact (30%): quantifiable metrics + strong action verbs
    - Brevity (20%): optimal word count (250-750 words) + bullet density
    - Style (25%): standard resume sections + contact completeness
    - Soft Skills (25%): leadership, collaboration, problem-solving signals
    """
    lower_text = text.lower()
    words = re.findall(r"\b\w+\b", text)
    word_count = len(words)

    # 1. Impact score
    verb_hits = sum(
        1 for v in IMPACT_VERBS if re.search(rf"\b{re.escape(v)}\b", lower_text)
    )
    metric_hits = len(
        re.findall(r"(\d+%|\$\d+|\d+\+|\d+x\b|\b\d{2,}\s*(?:users|clients|ms|hrs|hours))", lower_text)
    )
    impact_score = min(100, 35 + verb_hits * 5 + metric_hits * 8)

    # 2. Brevity score
    if 250 <= word_count <= 750:
        brevity_score = 92
    elif 150 <= word_count < 250 or 750 < word_count <= 1050:
        brevity_score = 78
    elif 75 <= word_count < 150 or 1050 < word_count <= 1400:
        brevity_score = 62
    else:
        brevity_score = 45
    bullet_lines = len(re.findall(r"(?m)^\s*[-*•]", text))
    if bullet_lines >= 4:
        brevity_score = min(100, brevity_score + 6)

    # 3. Style score
    section_hits = sum(
        1 for s in STYLE_SECTIONS if re.search(rf"\b{re.escape(s)}\b", lower_text)
    )
    contact_bonus = 0
    if parsed["email"] != "Not detected":
        contact_bonus += 15
    if parsed["phone"] != "Not detected":
        contact_bonus += 10
    style_score = min(100, 35 + section_hits * 8 + contact_bonus)

    # 4. Soft skills score
    soft_hits = sum(
        1
        for s in SOFT_SKILLS_LEXICON
        if re.search(rf"\b{re.escape(s)}\b", lower_text)
    )
    soft_skills_score = min(100, 40 + soft_hits * 9)

    # Overall weighted score + slight skill breadth bonus
    skill_bonus = min(6, len(parsed["skills"]) // 2)
    overall = round(
        0.30 * impact_score
        + 0.20 * brevity_score
        + 0.25 * style_score
        + 0.25 * soft_skills_score
        + skill_bonus
    )
    overall = max(0, min(100, overall))

    # Actionable feedback
    feedback = []
    if impact_score >= 80:
        feedback.append("Strong quantifiable impact metrics and action verbs.")
    else:
        feedback.append("Add more measurable results (percentages, latency, revenue).")

    if brevity_score >= 85:
        feedback.append(f"Optimal resume length ({word_count} words) for fast screening.")
    else:
        feedback.append(
            f"Resume length is {word_count} words; target 250-750 words with bullet points."
        )

    if len(parsed["skills"]) >= 6:
        feedback.append(
            f"Strong technical coverage ({len(parsed['skills'])}/24 tracked skills)."
        )
    else:
        feedback.append(
            f"Detected {len(parsed['skills'])}/24 tracked skills; highlight core tools clearly."
        )

    if soft_skills_score < 70:
        feedback.append("Include leadership, teamwork, or stakeholder communication examples.")

    scores = {
        "impact": int(impact_score),
        "brevity": int(brevity_score),
        "style": int(style_score),
        "soft_skills": int(soft_skills_score),
        "overall": int(overall),
    }
    return scores, feedback, word_count


# ---------------------------------------------------------------------------
# Auth & RBAC Decorators
# ---------------------------------------------------------------------------


def current_user():
    return session.get("user")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("login_page"))
        return fn(*args, **kwargs)

    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Authentication required"}), 401
        if user.get("role") != "admin":
            return jsonify({"error": "HR Admin privileges required"}), 403
        return fn(*args, **kwargs)

    return wrapper


# ---------------------------------------------------------------------------
# Frontend Page Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    return render_template(
        "index.html",
        user=current_user(),
        use_aws=USE_AWS,
        skills_vocab=SKILL_VOCABULARY,
        statuses=VALID_STATUSES,
    )


@app.route("/login")
def login_page():
    if current_user():
        return redirect(url_for("index"))
    return render_template("login.html", use_aws=USE_AWS)


@app.route("/upload")
@login_required
def upload_page():
    return render_template(
        "upload.html",
        user=current_user(),
        use_aws=USE_AWS,
        skills_vocab=SKILL_VOCABULARY,
    )


@app.route("/candidates/<candidate_id>")
@login_required
def candidate_detail_page(candidate_id):
    cand = db_get_candidate(candidate_id)
    user = current_user()
    if not cand:
        return render_template("candidate_detail.html", user=user, candidate=None, error="Candidate not found"), 404
    if user["role"] != "admin" and cand.get("uploaded_by") != user["user_id"]:
        return render_template("candidate_detail.html", user=user, candidate=None, error="Access denied: you can only view your own uploads."), 403
    return render_template(
        "candidate_detail.html",
        user=user,
        candidate=cand,
        statuses=VALID_STATUSES,
        use_aws=USE_AWS,
    )


@app.route("/activity")
@login_required
def activity_page():
    return render_template("activity.html", user=current_user(), use_aws=USE_AWS)


# ---------------------------------------------------------------------------
# REST API: Health & Authentication
# ---------------------------------------------------------------------------


@app.route("/api/health", methods=["GET"])
def api_health():
    return jsonify(
        {
            "status": "healthy",
            "service": "TalentAI",
            "storage_mode": "aws_dynamodb" if USE_AWS else "local_demo_json",
            "aws_region": AWS_REGION,
            "tables": {
                "users": DYNAMODB_USERS_TABLE,
                "candidates": DYNAMODB_CANDIDATES_TABLE,
                "activity_logs": DYNAMODB_ACTIVITY_TABLE,
            },
            "sns_mode": "aws_sns" if (USE_AWS and SNS_TOPIC_ARN) else "local_simulation",
            "timestamp": utc_now_iso(),
        }
    )


@app.route("/api/auth/me", methods=["GET"])
def api_auth_me():
    user = current_user()
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user})


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    user = db_get_user_by_email(email)
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    session_user = {
        "user_id": user["user_id"],
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
    }
    session["user"] = session_user
    return jsonify({"message": "Signed in successfully", "user": session_user})


@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not name or not email or len(password) < 6:
        return (
            jsonify(
                {"error": "Name, valid email, and password (min 6 chars) are required"}
            ),
            400,
        )

    if db_get_user_by_email(email):
        return jsonify({"error": "An account with this email already exists"}), 409

    # New registrations default to standard user role for least-privilege RBAC
    new_user = {
        "user_id": f"usr-{uuid.uuid4().hex[:8]}",
        "email": email,
        "name": name,
        "role": "user",
        "password_hash": generate_password_hash(password),
        "created_at": utc_now_iso(),
    }
    db_create_user(new_user)

    session_user = {
        "user_id": new_user["user_id"],
        "email": new_user["email"],
        "name": new_user["name"],
        "role": new_user["role"],
    }
    session["user"] = session_user
    return jsonify({"message": "Account created", "user": session_user}), 201


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    session.pop("user", None)
    return jsonify({"message": "Signed out"})


# ---------------------------------------------------------------------------
# REST API: Candidates, Extraction, Scoring, RBAC & CSV Export
# ---------------------------------------------------------------------------


@app.route("/api/candidates", methods=["GET"])
@login_required
def api_list_candidates():
    user = current_user()
    all_candidates = db_list_candidates()

    # RBAC: HR Admin sees full pipeline; standard users see only their uploads
    if user["role"] == "admin":
        scoped = all_candidates
    else:
        scoped = [c for c in all_candidates if c.get("uploaded_by") == user["user_id"]]

    search = (request.args.get("search") or "").strip().lower()
    status_filter = (request.args.get("status") or "").strip()
    skill_filter = (request.args.get("skill") or "").strip().lower()
    min_score = request.args.get("min_score", type=int)

    filtered = []
    for c in scoped:
        if status_filter and c.get("status") != status_filter:
            continue
        if min_score is not None and int(c.get("scores", {}).get("overall", 0)) < min_score:
            continue
        if skill_filter and not any(
            s.lower() == skill_filter for s in c.get("skills", [])
        ):
            continue
        if search:
            haystack = " ".join(
                [
                    c.get("candidate_name", ""),
                    c.get("email", ""),
                    c.get("job_role", ""),
                    " ".join(c.get("skills", [])),
                ]
            ).lower()
            if search not in haystack:
                continue
        filtered.append(c)

    return jsonify({"candidates": filtered, "total": len(filtered)})


@app.route("/api/candidates/upload", methods=["POST"])
@login_required
def api_upload_resume():
    user = current_user()
    job_role = (request.form.get("job_role") or "").strip() or "Software Engineer"
    pasted_text = (request.form.get("resume_text") or "").strip()
    uploaded_file = request.files.get("resume_file")

    if not uploaded_file and not pasted_text:
        return (
            jsonify({"error": "Please upload a PDF/DOCX/TXT file or paste resume text."}),
            400,
        )

    try:
        if uploaded_file and uploaded_file.filename:
            if not allowed_file(uploaded_file.filename):
                return (
                    jsonify({"error": "Unsupported format. Allowed: PDF, DOCX, TXT."}),
                    400,
                )
            filename = secure_filename(uploaded_file.filename)
            extracted_text, file_type = extract_text_from_upload(uploaded_file)
        else:
            filename = "Pasted_Resume.txt"
            extracted_text = pasted_text
            file_type = "txt"
    except Exception as exc:
        logger.exception("Resume text extraction failed")
        return jsonify({"error": f"Could not parse resume file: {exc}"}), 400

    if not extracted_text or len(extracted_text.strip()) < 20:
        return (
            jsonify(
                {"error": "Extracted text is too short or empty. Check file contents."}
            ),
            400,
        )

    parsed = parse_resume_nlp(extracted_text, fallback_filename=filename)
    scores, feedback, word_count = score_resume(extracted_text, parsed)

    now = utc_now_iso()
    candidate_id = f"cand-{uuid.uuid4().hex[:8]}"
    candidate = {
        "candidate_id": candidate_id,
        "uploaded_by": user["user_id"],
        "uploader_name": user["name"],
        "candidate_name": parsed["candidate_name"],
        "email": parsed["email"],
        "phone": parsed["phone"],
        "job_role": job_role,
        "filename": filename,
        "file_type": file_type,
        "skills": parsed["skills"],
        "scores": scores,
        "feedback": feedback,
        "status": "New",
        "word_count": word_count,
        "raw_text_preview": extracted_text[:320].replace("\n", " ").strip(),
        "created_at": now,
        "updated_at": now,
    }

    db_save_candidate(candidate)

    # Event-driven SNS notifications
    sns_log = publish_sns_event(
        event_type="RESUME_UPLOADED_AND_SCORED",
        subject=f"TalentAI: New Resume Scored ({scores['overall']}/100)",
        summary=f"Parsed {candidate['candidate_name']} ({file_type.upper()}) -> Overall Score {scores['overall']}/100",
        actor=user,
        candidate_id=candidate_id,
        payload={"job_role": job_role, "overall_score": scores["overall"]},
    )

    if scores["overall"] >= 80:
        publish_sns_event(
            event_type="HIGH_TALENT_CANDIDATE_ALERT",
            subject=f"TalentAI High-Talent Alert: {candidate['candidate_name']}",
            summary=f"High-talent alert: {candidate['candidate_name']} scored {scores['overall']}/100 for {job_role}",
            actor=user,
            candidate_id=candidate_id,
            payload={"overall_score": scores["overall"], "skills": parsed["skills"]},
        )

    return (
        jsonify(
            {
                "message": "Resume extracted, parsed, and scored successfully",
                "candidate": candidate,
                "sns_event": sns_log,
            }
        ),
        201,
    )


@app.route("/api/candidates/<candidate_id>", methods=["GET"])
@login_required
def api_get_candidate(candidate_id):
    user = current_user()
    cand = db_get_candidate(candidate_id)
    if not cand:
        return jsonify({"error": "Candidate not found"}), 404
    if user["role"] != "admin" and cand.get("uploaded_by") != user["user_id"]:
        return jsonify({"error": "Access denied"}), 403
    return jsonify({"candidate": cand})


@app.route("/api/candidates/<candidate_id>/status", methods=["PATCH"])
@admin_required
def api_update_candidate_status(candidate_id):
    user = current_user()
    cand = db_get_candidate(candidate_id)
    if not cand:
        return jsonify({"error": "Candidate not found"}), 404

    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    if new_status not in VALID_STATUSES:
        return (
            jsonify({"error": f"Invalid status. Must be one of: {VALID_STATUSES}"}),
            400,
        )

    old_status = cand.get("status", "New")
    cand["status"] = new_status
    cand["updated_at"] = utc_now_iso()
    db_save_candidate(cand)

    sns_log = publish_sns_event(
        event_type="CANDIDATE_STATUS_UPDATED",
        subject=f"TalentAI Status Update: {cand['candidate_name']}",
        summary=f"{cand['candidate_name']} moved from {old_status} to {new_status}",
        actor=user,
        candidate_id=candidate_id,
        payload={"old_status": old_status, "new_status": new_status},
    )

    return jsonify(
        {
            "message": f"Status updated to {new_status}",
            "candidate": cand,
            "sns_event": sns_log,
        }
    )


@app.route("/api/candidates/<candidate_id>", methods=["DELETE"])
@login_required
def api_delete_candidate(candidate_id):
    user = current_user()
    cand = db_get_candidate(candidate_id)
    if not cand:
        return jsonify({"error": "Candidate not found"}), 404
    if user["role"] != "admin" and cand.get("uploaded_by") != user["user_id"]:
        return jsonify({"error": "Access denied"}), 403

    db_delete_candidate(candidate_id)
    publish_sns_event(
        event_type="CANDIDATE_RECORD_DELETED",
        subject=f"TalentAI Record Deleted: {cand['candidate_name']}",
        summary=f"Deleted candidate record for {cand['candidate_name']} ({candidate_id})",
        actor=user,
        candidate_id=candidate_id,
    )
    return jsonify({"message": "Candidate record deleted"})


@app.route("/api/candidates/export", methods=["GET"])
@admin_required
def api_export_csv():
    user = current_user()
    candidates = db_list_candidates()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "Candidate ID",
            "Name",
            "Email",
            "Phone",
            "Target Role",
            "Status",
            "Overall Score",
            "Impact",
            "Brevity",
            "Style",
            "Soft Skills",
            "Skills Count",
            "Skills",
            "File Type",
            "Uploaded By",
            "Created At",
        ]
    )

    for c in candidates:
        scores = c.get("scores", {})
        writer.writerow(
            [
                c.get("candidate_id", ""),
                c.get("candidate_name", ""),
                c.get("email", ""),
                c.get("phone", ""),
                c.get("job_role", ""),
                c.get("status", ""),
                scores.get("overall", 0),
                scores.get("impact", 0),
                scores.get("brevity", 0),
                scores.get("style", 0),
                scores.get("soft_skills", 0),
                len(c.get("skills", [])),
                "; ".join(c.get("skills", [])),
                c.get("file_type", ""),
                c.get("uploader_name", ""),
                c.get("created_at", ""),
            ]
        )

    publish_sns_event(
        event_type="CSV_REPORT_EXPORTED",
        subject="TalentAI: Pipeline CSV Report Exported",
        summary=f"HR Admin {user['email']} exported {len(candidates)} candidate records to CSV",
        actor=user,
        payload={"record_count": len(candidates)},
    )

    csv_bytes = output.getvalue()
    return Response(
        csv_bytes,
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=talentai_pipeline_report.csv"
        },
    )


@app.route("/api/analytics", methods=["GET"])
@login_required
def api_analytics():
    user = current_user()
    all_candidates = db_list_candidates()
    scoped = (
        all_candidates
        if user["role"] == "admin"
        else [c for c in all_candidates if c.get("uploaded_by") == user["user_id"]]
    )

    total = len(scoped)
    avg_score = (
        round(
            sum(int(c.get("scores", {}).get("overall", 0)) for c in scoped) / total, 1
        )
        if total
        else 0
    )
    high_talent = sum(
        1 for c in scoped if int(c.get("scores", {}).get("overall", 0)) >= 80
    )
    shortlisted = sum(1 for c in scoped if c.get("status") == "Shortlisted")

    skill_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {s: 0 for s in VALID_STATUSES}
    for c in scoped:
        st = c.get("status", "New")
        status_counts[st] = status_counts.get(st, 0) + 1
        for sk in c.get("skills", []):
            skill_counts[sk] = skill_counts.get(sk, 0) + 1

    top_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)[:8]

    return jsonify(
        {
            "total_candidates": total,
            "average_score": avg_score,
            "high_talent_count": high_talent,
            "shortlisted_count": shortlisted,
            "status_counts": status_counts,
            "top_skills": [{"skill": k, "count": v} for k, v in top_skills],
        }
    )


@app.route("/api/activity", methods=["GET"])
@login_required
def api_activity():
    user = current_user()
    logs = db_list_activity_logs()
    if user["role"] != "admin":
        logs = [l for l in logs if l.get("actor_email") == user["email"]]
    return jsonify({"logs": logs[:50], "total": len(logs)})


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.errorhandler(413)
def file_too_large(_err):
    return jsonify({"error": "File exceeds 10 MB upload limit"}), 413


@app.errorhandler(404)
def not_found(_err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Endpoint not found"}), 404
    return render_template("index.html", user=current_user(), use_aws=USE_AWS, skills_vocab=SKILL_VOCABULARY, statuses=VALID_STATUSES), 404


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=False)
