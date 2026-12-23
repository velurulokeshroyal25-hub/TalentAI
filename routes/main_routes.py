"""Primary user routes: landing, upload, dashboard, candidate detail, compare, architecture."""

from __future__ import annotations

import uuid
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.utils import secure_filename

from auth.decorators import is_admin, login_required
from models.database import (
    compute_pipeline_stats,
    delete_candidate,
    get_candidate_by_id,
    get_candidates_by_ids,
    list_activity_logs,
    list_candidates,
    log_activity,
)
from services.extractor import ExtractionError, detect_extension
from services.parser import SKILL_VOCABULARY
from services.pipeline import process_resume_upload

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    return render_template(
        "index.html",
        skill_count=len(SKILL_VOCABULARY),
        skills_preview=SKILL_VOCABULARY[:12],
    )


@main_bp.route("/architecture")
def architecture():
    return render_template("architecture.html", skills=SKILL_VOCABULARY)


@main_bp.route("/dashboard")
@login_required
def dashboard():
    db_path = current_app.config["DATABASE_PATH"]
    user_id = session["user_id"]
    search = request.args.get("q", "").strip()
    sort_by = request.args.get("sort", "created_at")
    sort_dir = request.args.get("dir", "desc")

    # Standard users strictly see ONLY their own uploaded resumes.
    candidates = list_candidates(
        db_path,
        owner_id=user_id,
        search=search or None,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    stats = compute_pipeline_stats(db_path, owner_id=user_id)
    return render_template(
        "dashboard.html",
        candidates=candidates,
        stats=stats,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        skills=SKILL_VOCABULARY,
    )


@main_bp.route("/upload", methods=["POST"])
@login_required
def upload():
    file = request.files.get("resume")
    if file is None or not file.filename:
        flash("Please choose a PDF, DOCX, or TXT resume to upload.", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    original_name = secure_filename(file.filename)
    if not original_name:
        flash("Invalid filename.", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    ext = detect_extension(original_name)
    allowed = current_app.config["ALLOWED_EXTENSIONS"]
    if ext not in allowed:
        log_activity(
            db_path=current_app.config["DATABASE_PATH"],
            event_type="UPLOAD_REJECTED",
            stage="Ingest",
            status="warning",
            user_id=session["user_id"],
            user_email=session["email"],
            message=f"Rejected unsupported file extension '.{ext or 'none'}' ({original_name}).",
        )
        flash("Unsupported file format. Allowed formats: PDF, DOCX, TXT.", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    dest_path = upload_dir / stored_name
    file.save(str(dest_path))
    file_size = dest_path.stat().st_size

    try:
        candidate = process_resume_upload(
            db_path=current_app.config["DATABASE_PATH"],
            file_path=dest_path,
            original_filename=original_name,
            stored_filename=stored_name,
            file_type=ext,
            file_size_bytes=file_size,
            owner_id=session["user_id"],
            owner_email=session["email"],
        )
    except ExtractionError as exc:
        dest_path.unlink(missing_ok=True)
        flash(f"Could not process resume: {exc}", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))
    except Exception:
        dest_path.unlink(missing_ok=True)
        flash("An unexpected error occurred while processing the resume.", "danger")
        return redirect(request.referrer or url_for("main.dashboard"))

    flash(
        f"Processed '{candidate['extracted_name']}' — Talent Score: {candidate['overall_score']}/100 "
        f"({candidate['tier']}) in {candidate['processing_ms']} ms.",
        "success",
    )
    return redirect(url_for("main.candidate_detail", candidate_id=candidate["id"]))


@main_bp.route("/candidate/<int:candidate_id>")
@login_required
def candidate_detail(candidate_id: int):
    db_path = current_app.config["DATABASE_PATH"]
    candidate = get_candidate_by_id(db_path, candidate_id)
    if not candidate:
        abort(404)

    # Enforce strict ownership OR HR admin role (prevents IDOR).
    if candidate["owner_id"] != session["user_id"] and not is_admin():
        log_activity(
            db_path=db_path,
            event_type="ACCESS_DENIED",
            stage="RBAC",
            status="warning",
            user_id=session["user_id"],
            user_email=session["email"],
            message=f"Denied unauthorized view attempt for candidate #{candidate_id}.",
            metadata={"candidate_id": candidate_id},
        )
        abort(403)

    events = list_activity_logs(db_path, limit=25, correlation_id=candidate["correlation_id"])
    events.reverse()  # Chronological order for pipeline timeline

    matched_set = set(candidate["skills"])
    missing_skills = [s for s in SKILL_VOCABULARY if s not in matched_set]

    return render_template(
        "candidate_detail.html",
        candidate=candidate,
        events=events,
        missing_skills=missing_skills,
        all_skills=SKILL_VOCABULARY,
    )


@main_bp.route("/candidate/<int:candidate_id>/delete", methods=["POST"])
@login_required
def candidate_delete(candidate_id: int):
    db_path = current_app.config["DATABASE_PATH"]
    candidate = get_candidate_by_id(db_path, candidate_id)
    if not candidate:
        abort(404)

    if candidate["owner_id"] != session["user_id"] and not is_admin():
        log_activity(
            db_path=db_path,
            event_type="ACCESS_DENIED",
            stage="RBAC",
            status="warning",
            user_id=session["user_id"],
            user_email=session["email"],
            message=f"Denied unauthorized delete attempt for candidate #{candidate_id}.",
            metadata={"candidate_id": candidate_id},
        )
        abort(403)

    deleted = delete_candidate(db_path, candidate_id)
    if deleted:
        stored = Path(current_app.config["UPLOAD_FOLDER"]) / deleted["stored_filename"]
        stored.unlink(missing_ok=True)
        log_activity(
            db_path=db_path,
            event_type="CANDIDATE_DELETED",
            stage="Manage",
            user_id=session["user_id"],
            user_email=session["email"],
            correlation_id=deleted["correlation_id"],
            message=f"Deleted candidate #{candidate_id} ({deleted['extracted_name']}).",
        )
        flash(f"Removed candidate '{deleted['extracted_name']}'.", "info")

    return redirect(url_for("admin.dashboard" if is_admin() else "main.dashboard"))


@main_bp.route("/compare")
@login_required
def compare():
    raw_ids = request.args.getlist("ids")
    ids: list[int] = []
    for raw in raw_ids:
        for piece in raw.split(","):
            piece = piece.strip()
            if piece.isdigit():
                val = int(piece)
                if val not in ids:
                    ids.append(val)

    owner_scope = None if is_admin() else session["user_id"]
    selected = get_candidates_by_ids(
        current_app.config["DATABASE_PATH"],
        ids[:4],
        owner_id=owner_scope,
    )
    available = list_candidates(
        current_app.config["DATABASE_PATH"],
        owner_id=owner_scope,
        sort_by="overall_score",
        sort_dir="desc",
    )
    return render_template(
        "compare.html",
        selected=selected,
        available=available,
        selected_ids=[c["id"] for c in selected],
    )
