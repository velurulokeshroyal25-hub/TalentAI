"""HR Admin routes: full pipeline dashboard, CSV export, audit logs, stats JSON API."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, jsonify, render_template, request, session

from auth.decorators import admin_required
from models.database import (
    compute_pipeline_stats,
    list_activity_logs,
    list_candidates,
    list_users_with_counts,
    log_activity,
)
from services.parser import SKILL_VOCABULARY

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _safe_csv_cell(value: object) -> str:
    """Neutralize spreadsheet formula injection (CWE-1236)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    db_path = current_app.config["DATABASE_PATH"]
    search = request.args.get("q", "").strip()
    skill = request.args.get("skill", "").strip()
    file_type = request.args.get("format", "").strip().lower()
    min_score_raw = request.args.get("min_score", "").strip()
    sort_by = request.args.get("sort", "overall_score")
    sort_dir = request.args.get("dir", "desc")

    min_score: float | None = None
    if min_score_raw:
        try:
            min_score = float(min_score_raw)
        except ValueError:
            min_score = None

    candidates = list_candidates(
        db_path,
        owner_id=None,  # HR Admins see the entire pipeline
        search=search or None,
        skill=skill or None,
        min_score=min_score,
        file_type=file_type or None,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    stats = compute_pipeline_stats(db_path, owner_id=None)
    recent_logs = list_activity_logs(db_path, limit=12)
    users = list_users_with_counts(db_path)

    return render_template(
        "admin_dashboard.html",
        candidates=candidates,
        stats=stats,
        recent_logs=recent_logs,
        users=users,
        skills=SKILL_VOCABULARY,
        filters={
            "q": search,
            "skill": skill,
            "format": file_type,
            "min_score": min_score_raw,
            "sort": sort_by,
            "dir": sort_dir,
        },
    )


@admin_bp.route("/export/csv")
@admin_required
def export_csv():
    db_path = current_app.config["DATABASE_PATH"]
    search = request.args.get("q", "").strip()
    skill = request.args.get("skill", "").strip()
    file_type = request.args.get("format", "").strip().lower()
    min_score_raw = request.args.get("min_score", "").strip()

    min_score: float | None = None
    if min_score_raw:
        try:
            min_score = float(min_score_raw)
        except ValueError:
            min_score = None

    candidates = list_candidates(
        db_path,
        owner_id=None,
        search=search or None,
        skill=skill or None,
        min_score=min_score,
        file_type=file_type or None,
        sort_by="overall_score",
        sort_dir="desc",
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "ID",
            "Correlation ID",
            "Candidate Name",
            "Email",
            "Phone",
            "File Name",
            "Format",
            "Skill Count",
            "Skills",
            "Education",
            "Experience (Years)",
            "Impact Score",
            "Brevity Score",
            "Style Score",
            "Soft Skills Score",
            "Overall Talent Score",
            "Tier",
            "Processing (ms)",
            "Uploaded By",
            "Uploaded At (UTC)",
        ]
    )

    for c in candidates:
        writer.writerow(
            [
                c["id"],
                _safe_csv_cell(c["correlation_id"]),
                _safe_csv_cell(c["extracted_name"]),
                _safe_csv_cell(c["extracted_email"] or ""),
                _safe_csv_cell(c["extracted_phone"] or ""),
                _safe_csv_cell(c["original_filename"]),
                c["file_type"].upper(),
                c["skill_count"],
                _safe_csv_cell("; ".join(c["skills"])),
                _safe_csv_cell("; ".join(c["education"])),
                "" if c["experience_years"] is None else c["experience_years"],
                c["impact_score"],
                c["brevity_score"],
                c["style_score"],
                c["soft_skills_score"],
                c["overall_score"],
                _safe_csv_cell(c["tier"]),
                c["processing_ms"],
                _safe_csv_cell(c["owner_email"]),
                c["created_at"],
            ]
        )

    log_activity(
        db_path=db_path,
        event_type="CSV_EXPORTED",
        stage="Report",
        user_id=session["user_id"],
        user_email=session["email"],
        message=f"Exported {len(candidates)} candidate record(s) to CSV.",
        metadata={"row_count": len(candidates)},
    )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Response(
        buffer.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="talentai_candidates_{stamp}.csv"'},
    )


@admin_bp.route("/logs")
@admin_required
def logs():
    event_type = request.args.get("event_type", "").strip()
    status = request.args.get("status", "").strip()
    records = list_activity_logs(
        current_app.config["DATABASE_PATH"],
        limit=250,
        event_type=event_type or None,
        status=status or None,
    )
    event_types = [
        "RESUME_UPLOADED",
        "TEXT_EXTRACTED",
        "PROFILE_PARSED",
        "TALENT_SCORED",
        "RECORD_PERSISTED",
        "PIPELINE_FAILED",
        "UPLOAD_REJECTED",
        "CSV_EXPORTED",
        "CANDIDATE_DELETED",
        "USER_REGISTERED",
        "USER_LOGIN",
        "USER_LOGOUT",
        "LOGIN_FAILED",
        "ACCESS_DENIED",
    ]
    return render_template(
        "admin_logs.html",
        logs=records,
        event_types=event_types,
        selected_event=event_type,
        selected_status=status,
    )


@admin_bp.route("/api/stats")
@admin_required
def api_stats():
    """JSON stats endpoint for real-time monitoring / dashboards."""
    return jsonify(compute_pipeline_stats(current_app.config["DATABASE_PATH"], owner_id=None))
