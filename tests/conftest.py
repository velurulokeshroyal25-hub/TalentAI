"""Pytest fixtures for TalentAI test suite."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app
from models.database import create_user
from sample_resumes.generate_samples import generate_all


@pytest.fixture(scope="session")
def sample_resume_dir(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("sample_resumes")
    generate_all(out)
    return out


@pytest.fixture()
def app(tmp_path: Path):
    db_path = tmp_path / "test_talentai.db"
    upload_dir = tmp_path / "uploads"
    application = create_app(
        "testing",
        overrides={
            "DATABASE_PATH": str(db_path),
            "UPLOAD_FOLDER": str(upload_dir),
            "SECRET_KEY": "test-secret-key-not-for-prod",
            "CSRF_ENABLED": False,
            "SEED_DEFAULT_USERS": False,
        },
    )
    return application


@pytest.fixture()
def seeded_users(app):
    db_path = app.config["DATABASE_PATH"]
    admin = create_user(db_path, "HR Admin", "admin@test.local", "AdminPass!123", role="admin")
    alice = create_user(db_path, "Alice User", "alice@test.local", "AlicePass!123", role="user")
    bob = create_user(db_path, "Bob User", "bob@test.local", "BobPass!123", role="user")
    return {"admin": admin, "alice": alice, "bob": bob}


@pytest.fixture()
def client(app):
    return app.test_client()


def login_as(client, email: str, password: str):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=False)
