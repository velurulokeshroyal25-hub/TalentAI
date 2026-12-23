"""SQLite persistence layer for users, candidates, and event-driven activity logs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from werkzeug.security import generate_password_hash


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def get_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    """Open a configured SQLite connection and guarantee closure on exit."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'admin')) DEFAULT 'user',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL,
    correlation_id TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    file_type TEXT NOT NULL CHECK(file_type IN ('pdf', 'docx', 'txt')),
    file_size_bytes INTEGER NOT NULL,
    raw_text TEXT NOT NULL,
    extracted_name TEXT NOT NULL,
    extracted_email TEXT,
    extracted_phone TEXT,
    skills_json TEXT NOT NULL,
    skill_count INTEGER NOT NULL DEFAULT 0,
    education_json TEXT NOT NULL DEFAULT '[]',
    experience_years REAL,
    impact_score REAL NOT NULL,
    brevity_score REAL NOT NULL,
    style_score REAL NOT NULL,
    soft_skills_score REAL NOT NULL,
    overall_score REAL NOT NULL,
    tier TEXT NOT NULL,
    score_details_json TEXT NOT NULL,
    recommendations_json TEXT NOT NULL,
    processing_ms REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'processed',
    created_at TEXT NOT NULL,
    FOREIGN KEY(owner_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id TEXT,
    user_id INTEGER,
    user_email TEXT,
    event_type TEXT NOT NULL,
    stage TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('success', 'warning', 'error')) DEFAULT 'success',
    duration_ms REAL,
    message TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_candidates_owner ON candidates(owner_id);
CREATE INDEX IF NOT EXISTS idx_candidates_score ON candidates(overall_score DESC);
CREATE INDEX IF NOT EXISTS idx_logs_event_type ON activity_logs(event_type);
CREATE INDEX IF NOT EXISTS idx_logs_created_at ON activity_logs(created_at DESC);
"""


def init_db(
    db_path: str,
    seed_defaults: bool = False,
    admin_email: str = "admin@talentai.local",
    admin_password: str = "Admin@12345",
    user_email: str = "user@talentai.local",
    user_password: str = "User@12345",
) -> None:
    """Create tables/indexes and optionally seed initial HR admin and standard user."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        if seed_defaults:
            count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if count == 0:
                now = utc_now_iso()
                conn.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, role, created_at)
                    VALUES (?, ?, ?, 'admin', ?)
                    """,
                    ("HR Administrator", admin_email.lower(), generate_password_hash(admin_password), now),
                )
                conn.execute(
                    """
                    INSERT INTO users (full_name, email, password_hash, role, created_at)
                    VALUES (?, ?, ?, 'user', ?)
                    """,
                    ("Standard Applicant", user_email.lower(), generate_password_hash(user_password), now),
                )
                conn.commit()


# --- User helpers ---

def create_user(db_path: str, full_name: str, email: str, password: str, role: str = "user") -> dict[str, Any]:
    """Create a new user and return the user row dict."""
    if role not in {"user", "admin"}:
        raise ValueError("Invalid role specified.")
    now = utc_now_iso()
    password_hash = generate_password_hash(password)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (full_name.strip(), email.strip().lower(), password_hash, role, now),
        )
        conn.commit()
        row = conn.execute("SELECT id, full_name, email, role, created_at FROM users WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return dict(row)


def get_user_by_email(db_path: str, email: str) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email.strip(),)).fetchone()
        return dict(row) if row else None


def get_user_by_id(db_path: str, user_id: int) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, full_name, email, role, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return dict(row) if row else None


def list_users_with_counts(db_path: str) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.full_name, u.email, u.role, u.created_at,
                   COUNT(c.id) AS upload_count,
                   ROUND(AVG(c.overall_score), 1) AS avg_score
            FROM users u
            LEFT JOIN candidates c ON c.owner_id = u.id
            GROUP BY u.id
            ORDER BY u.role DESC, u.created_at ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]


# --- Candidate helpers ---

def _hydrate_candidate(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    item = dict(row)
    item["skills"] = json.loads(item.get("skills_json") or "[]")
    item["education"] = json.loads(item.get("education_json") or "[]")
    item["score_details"] = json.loads(item.get("score_details_json") or "{}")
    item["recommendations"] = json.loads(item.get("recommendations_json") or "[]")
    return item


def insert_candidate(db_path: str, data: dict[str, Any]) -> dict[str, Any]:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO candidates (
                owner_id, correlation_id, original_filename, stored_filename, file_type,
                file_size_bytes, raw_text, extracted_name, extracted_email, extracted_phone,
                skills_json, skill_count, education_json, experience_years,
                impact_score, brevity_score, style_score, soft_skills_score,
                overall_score, tier, score_details_json, recommendations_json,
                processing_ms, status, created_at
            ) VALUES (
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?, ?,
                ?, ?, ?
            )
            """,
            (
                data["owner_id"],
                data["correlation_id"],
                data["original_filename"],
                data["stored_filename"],
                data["file_type"],
                data["file_size_bytes"],
                data["raw_text"],
                data["extracted_name"],
                data.get("extracted_email"),
                data.get("extracted_phone"),
                json.dumps(data.get("skills", [])),
                len(data.get("skills", [])),
                json.dumps(data.get("education", [])),
                data.get("experience_years"),
                data["impact_score"],
                data["brevity_score"],
                data["style_score"],
                data["soft_skills_score"],
                data["overall_score"],
                data["tier"],
                json.dumps(data.get("score_details", {})),
                json.dumps(data.get("recommendations", [])),
                data.get("processing_ms", 0.0),
                data.get("status", "processed"),
                now,
            ),
        )
        conn.commit()
        row = conn.execute(
            """
            SELECT c.*, u.full_name AS owner_name, u.email AS owner_email
            FROM candidates c
            JOIN users u ON u.id = c.owner_id
            WHERE c.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        return _hydrate_candidate(row)  # type: ignore[return-value]


def get_candidate_by_id(db_path: str, candidate_id: int) -> dict[str, Any] | None:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT c.*, u.full_name AS owner_name, u.email AS owner_email
            FROM candidates c
            JOIN users u ON u.id = c.owner_id
            WHERE c.id = ?
            """,
            (candidate_id,),
        ).fetchone()
        return _hydrate_candidate(row)


def list_candidates(
    db_path: str,
    owner_id: int | None = None,
    search: str | None = None,
    skill: str | None = None,
    min_score: float | None = None,
    file_type: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> list[dict[str, Any]]:
    allowed_sorts = {
        "created_at": "c.created_at",
        "overall_score": "c.overall_score",
        "impact_score": "c.impact_score",
        "brevity_score": "c.brevity_score",
        "style_score": "c.style_score",
        "soft_skills_score": "c.soft_skills_score",
        "skill_count": "c.skill_count",
        "extracted_name": "c.extracted_name",
    }
    order_col = allowed_sorts.get(sort_by, "c.created_at")
    order_dir = "ASC" if sort_dir.lower() == "asc" else "DESC"

    clauses: list[str] = []
    params: list[Any] = []

    if owner_id is not None:
        clauses.append("c.owner_id = ?")
        params.append(owner_id)
    if search:
        like = f"%{search.strip()}%"
        clauses.append(
            "(c.extracted_name LIKE ? OR c.extracted_email LIKE ? OR c.original_filename LIKE ? OR c.skills_json LIKE ?)"
        )
        params.extend([like, like, like, like])
    if skill:
        clauses.append("c.skills_json LIKE ?")
        params.append(f'%"{skill.strip()}"%')
    if min_score is not None:
        clauses.append("c.overall_score >= ?")
        params.append(min_score)
    if file_type and file_type in {"pdf", "docx", "txt"}:
        clauses.append("c.file_type = ?")
        params.append(file_type)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT c.*, u.full_name AS owner_name, u.email AS owner_email
        FROM candidates c
        JOIN users u ON u.id = c.owner_id
        {where_sql}
        ORDER BY {order_col} {order_dir}, c.id DESC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [_hydrate_candidate(r) for r in rows if r is not None]  # type: ignore[misc]


def get_candidates_by_ids(db_path: str, ids: list[int], owner_id: int | None = None) -> list[dict[str, Any]]:
    if not ids:
        return []
    placeholders = ",".join("?" for _ in ids)
    params: list[Any] = list(ids)
    owner_clause = ""
    if owner_id is not None:
        owner_clause = "AND c.owner_id = ?"
        params.append(owner_id)
    query = f"""
        SELECT c.*, u.full_name AS owner_name, u.email AS owner_email
        FROM candidates c
        JOIN users u ON u.id = c.owner_id
        WHERE c.id IN ({placeholders}) {owner_clause}
        ORDER BY c.overall_score DESC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
        return [_hydrate_candidate(r) for r in rows if r is not None]  # type: ignore[misc]


def delete_candidate(db_path: str, candidate_id: int) -> dict[str, Any] | None:
    record = get_candidate_by_id(db_path, candidate_id)
    if not record:
        return None
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM candidates WHERE id = ?", (candidate_id,))
        conn.commit()
    return record


# --- Activity log helpers ---

def log_activity(
    db_path: str,
    event_type: str,
    stage: str,
    message: str,
    status: str = "success",
    user_id: int | None = None,
    user_email: str | None = None,
    correlation_id: str | None = None,
    duration_ms: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> int:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO activity_logs (
                correlation_id, user_id, user_email, event_type, stage, status,
                duration_ms, message, metadata_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                correlation_id,
                user_id,
                user_email,
                event_type,
                stage,
                status if status in {"success", "warning", "error"} else "success",
                duration_ms,
                message,
                json.dumps(metadata or {}),
                now,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_activity_logs(
    db_path: str,
    limit: int = 100,
    event_type: str | None = None,
    status: str | None = None,
    correlation_id: str | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if event_type:
        clauses.append("event_type = ?")
        params.append(event_type)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if correlation_id:
        clauses.append("correlation_id = ?")
        params.append(correlation_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(max(1, min(limit, 500)))
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT * FROM activity_logs
            {where_sql}
            ORDER BY id DESC
            LIMIT ?
            """,
            params,
        ).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(item.get("metadata_json") or "{}")
            results.append(item)
        return results


# --- Analytics helpers ---

def compute_pipeline_stats(db_path: str, owner_id: int | None = None) -> dict[str, Any]:
    candidates = list_candidates(db_path, owner_id=owner_id)
    total = len(candidates)
    if total == 0:
        return {
            "total_resumes": 0,
            "avg_overall": 0.0,
            "avg_impact": 0.0,
            "avg_brevity": 0.0,
            "avg_style": 0.0,
            "avg_soft_skills": 0.0,
            "avg_processing_ms": 0.0,
            "top_score": 0.0,
            "strong_matches": 0,
            "tier_counts": {"Strong Match": 0, "Qualified": 0, "Developing": 0, "Needs Review": 0},
            "format_counts": {"pdf": 0, "docx": 0, "txt": 0},
            "score_buckets": {"0-39": 0, "40-59": 0, "60-79": 0, "80-100": 0},
            "top_skills": [],
        }

    tier_counts = {"Strong Match": 0, "Qualified": 0, "Developing": 0, "Needs Review": 0}
    format_counts = {"pdf": 0, "docx": 0, "txt": 0}
    score_buckets = {"0-39": 0, "40-59": 0, "60-79": 0, "80-100": 0}
    skill_freq: dict[str, int] = {}

    for c in candidates:
        tier_counts[c["tier"]] = tier_counts.get(c["tier"], 0) + 1
        format_counts[c["file_type"]] = format_counts.get(c["file_type"], 0) + 1
        s = c["overall_score"]
        if s >= 80:
            score_buckets["80-100"] += 1
        elif s >= 60:
            score_buckets["60-79"] += 1
        elif s >= 40:
            score_buckets["40-59"] += 1
        else:
            score_buckets["0-39"] += 1
        for sk in c["skills"]:
            skill_freq[sk] = skill_freq.get(sk, 0) + 1

    top_skills = sorted(skill_freq.items(), key=lambda x: (-x[1], x[0]))[:10]

    return {
        "total_resumes": total,
        "avg_overall": round(sum(c["overall_score"] for c in candidates) / total, 1),
        "avg_impact": round(sum(c["impact_score"] for c in candidates) / total, 1),
        "avg_brevity": round(sum(c["brevity_score"] for c in candidates) / total, 1),
        "avg_style": round(sum(c["style_score"] for c in candidates) / total, 1),
        "avg_soft_skills": round(sum(c["soft_skills_score"] for c in candidates) / total, 1),
        "avg_processing_ms": round(sum(c["processing_ms"] for c in candidates) / total, 1),
        "top_score": round(max(c["overall_score"] for c in candidates), 1),
        "strong_matches": tier_counts["Strong Match"],
        "tier_counts": tier_counts,
        "format_counts": format_counts,
        "score_buckets": score_buckets,
        "top_skills": [{"name": k, "count": v} for k, v in top_skills],
    }
