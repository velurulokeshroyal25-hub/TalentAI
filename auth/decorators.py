"""Role-based access control (RBAC) decorators and session helpers."""

from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import abort, current_app, flash, redirect, request, session, url_for

from models.database import log_activity


def current_user_info() -> dict | None:
    """Return active session user metadata or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return {
        "id": user_id,
        "full_name": session.get("full_name", "User"),
        "email": session.get("email", ""),
        "role": session.get("role", "user"),
    }


def is_admin() -> bool:
    return session.get("role") == "admin"


def login_required(view: Callable) -> Callable:
    """Require an authenticated session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view: Callable) -> Callable:
    """Require an authenticated HR Admin role; log and return 403 otherwise."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to access the admin dashboard.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        if session.get("role") != "admin":
            log_activity(
                db_path=current_app.config["DATABASE_PATH"],
                event_type="ACCESS_DENIED",
                stage="RBAC",
                status="warning",
                user_id=session.get("user_id"),
                user_email=session.get("email"),
                message=f"Standard user attempted unauthorized access to {request.path}.",
                metadata={"path": request.path, "method": request.method},
            )
            abort(403)
        return view(*args, **kwargs)

    return wrapped
