"""Authentication routes: register, login, logout."""

from __future__ import annotations

import re

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from models.database import create_user, get_user_by_email, log_activity

auth_bp = Blueprint("auth", __name__)

EMAIL_SIMPLE_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("admin.dashboard" if session.get("role") == "admin" else "main.dashboard"))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        if len(full_name) < 2:
            flash("Please enter your full name (at least 2 characters).", "danger")
        elif not EMAIL_SIMPLE_RE.match(email):
            flash("Please provide a valid email address.", "danger")
        elif len(password) < 8:
            flash("Password must be at least 8 characters long.", "danger")
        elif password != confirm:
            flash("Passwords do not match.", "danger")
        elif get_user_by_email(current_app.config["DATABASE_PATH"], email):
            flash("An account with that email already exists.", "danger")
        else:
            # Always assign standard 'user' role on self-registration (prevents privilege escalation).
            user = create_user(
                current_app.config["DATABASE_PATH"],
                full_name=full_name,
                email=email,
                password=password,
                role="user",
            )
            log_activity(
                db_path=current_app.config["DATABASE_PATH"],
                event_type="USER_REGISTERED",
                stage="Auth",
                user_id=user["id"],
                user_email=user["email"],
                message=f"Registered new standard user '{user['email']}'.",
            )
            flash("Account created successfully! Please sign in.", "success")
            return redirect(url_for("auth.login"))

    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("admin.dashboard" if session.get("role") == "admin" else "main.dashboard"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        db_path = current_app.config["DATABASE_PATH"]
        user = get_user_by_email(db_path, email)

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.permanent = True
            session["user_id"] = user["id"]
            session["full_name"] = user["full_name"]
            session["email"] = user["email"]
            session["role"] = user["role"]

            log_activity(
                db_path=db_path,
                event_type="USER_LOGIN",
                stage="Auth",
                user_id=user["id"],
                user_email=user["email"],
                message=f"User signed in with role '{user['role']}'.",
            )
            next_url = request.args.get("next", "")
            # Safe local redirect check (prevents open redirect)
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            if user["role"] == "admin":
                return redirect(url_for("admin.dashboard"))
            return redirect(url_for("main.dashboard"))

        log_activity(
            db_path=db_path,
            event_type="LOGIN_FAILED",
            stage="Auth",
            status="warning",
            user_email=email or None,
            message=f"Failed login attempt for '{email or 'blank'}'.",
        )
        flash("Invalid email or password.", "danger")

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    user_id = session.get("user_id")
    user_email = session.get("email")
    if user_id:
        log_activity(
            db_path=current_app.config["DATABASE_PATH"],
            event_type="USER_LOGOUT",
            stage="Auth",
            user_id=user_id,
            user_email=user_email,
            message=f"User '{user_email}' signed out.",
        )
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))
