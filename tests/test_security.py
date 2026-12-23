"""Security & RBAC tests: access control, IDOR, CSRF, file validation, CSV injection."""

from __future__ import annotations

import io
from pathlib import Path

from app import create_app
from models.database import list_activity_logs
from routes.admin_routes import _safe_csv_cell
from tests.conftest import login_as


def _upload_sample(client, sample_path: Path, filename: str | None = None):
    data = sample_path.read_bytes()
    return client.post(
        "/upload",
        data={"resume": (io.BytesIO(data), filename or sample_path.name)},
        content_type="multipart/form-data",
        follow_redirects=False,
    )


def test_unauthenticated_users_redirected(client):
    assert client.get("/dashboard").status_code == 302
    assert client.get("/admin/dashboard").status_code == 302
    assert client.get("/admin/export/csv").status_code == 302


def test_rbac_blocks_standard_user_from_admin_routes(app, client, seeded_users, sample_resume_dir: Path):
    login_as(client, "alice@test.local", "AlicePass!123")
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/admin/export/csv").status_code == 403
    assert client.get("/admin/logs").status_code == 403
    assert client.get("/admin/api/stats").status_code == 403

    # Verify ACCESS_DENIED audit events were logged
    denied = list_activity_logs(app.config["DATABASE_PATH"], event_type="ACCESS_DENIED")
    assert len(denied) >= 4


def test_idor_prevention_user_cannot_view_or_delete_other_users_resume(
    app, client, seeded_users, sample_resume_dir: Path
):
    # Alice uploads a resume
    login_as(client, "alice@test.local", "AlicePass!123")
    res = _upload_sample(client, sample_resume_dir / "maya_lin_senior_backend.txt")
    assert res.status_code == 302
    alice_candidate_url = res.headers["Location"]
    client.post("/logout")

    # Bob tries to view & delete Alice's resume
    login_as(client, "bob@test.local", "BobPass!123")
    assert client.get(alice_candidate_url).status_code == 403
    assert client.post(f"{alice_candidate_url}/delete").status_code == 403
    # Bob's dashboard must NOT contain Alice's resume
    bob_dash = client.get("/dashboard").get_data(as_text=True)
    assert "Maya Lin" not in bob_dash
    client.post("/logout")

    # HR Admin CAN view Alice's resume and export CSV
    login_as(client, "admin@test.local", "AdminPass!123")
    assert client.get(alice_candidate_url).status_code == 200
    csv_res = client.get("/admin/export/csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.content_type
    assert "Maya Lin" in csv_res.get_data(as_text=True)


def test_self_registration_cannot_escalate_to_admin(app, client):
    res = client.post(
        "/register",
        data={
            "full_name": "Evil Tester",
            "email": "evil@test.local",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
            "role": "admin",  # attempted mass-assignment / privilege escalation
        },
        follow_redirects=True,
    )
    assert res.status_code == 200
    login_as(client, "evil@test.local", "StrongPassword!1")
    assert client.get("/admin/dashboard").status_code == 403


def test_upload_rejects_bad_extension_and_spoofed_magic_bytes(app, client, seeded_users):
    login_as(client, "alice@test.local", "AlicePass!123")

    # Disallowed executable extension
    res_exe = client.post(
        "/upload",
        data={"resume": (io.BytesIO(b"MZfakeexe"), "malware.exe")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert "Unsupported file format" in res_exe.get_data(as_text=True)

    # Spoofed PDF (plain text disguised as .pdf)
    res_pdf = client.post(
        "/upload",
        data={"resume": (io.BytesIO(b"Not really a PDF file content here"), "fake.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert "Invalid PDF file signature" in res_pdf.get_data(as_text=True)


def test_csrf_protection_enabled_in_non_test_mode(tmp_path: Path):
    strict_app = create_app(
        "development",
        overrides={
            "DATABASE_PATH": str(tmp_path / "csrf.db"),
            "UPLOAD_FOLDER": str(tmp_path / "uploads"),
            "CSRF_ENABLED": True,
            "SEED_DEFAULT_USERS": True,
        },
    )
    c = strict_app.test_client()
    # POST without CSRF token must return 403
    res = c.post("/login", data={"email": "admin@talentai.local", "password": "Admin@12345"})
    assert res.status_code == 403


def test_csv_formula_injection_mitigation():
    assert _safe_csv_cell("=CMD|' /C calc'!A0").startswith("'=")
    assert _safe_csv_cell("+12345").startswith("'+")
    assert _safe_csv_cell("-SUM(A1:A2)").startswith("'-")
    assert _safe_csv_cell("@evil").startswith("'@")
    assert _safe_csv_cell("Normal Name") == "Normal Name"


def test_security_headers_present(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"
    assert "default-src 'self'" in res.headers.get("Content-Security-Policy", "")
