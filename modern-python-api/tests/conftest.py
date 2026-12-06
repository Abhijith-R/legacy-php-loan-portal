"""Shared fixtures: fresh seeded SQLite DB + FastAPI TestClient per test."""

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LOAN_API_DB", str(tmp_path / "loans.db"))
    monkeypatch.setenv("LOAN_API_LOG_DIR", str(tmp_path / "logs"))

    # config reads env lazily; the audit logger caches a FileHandler, so reset it
    from app.services import audit
    audit.reset_logger_for_tests()

    from app import db, seed
    db.init_db()
    seed.seed_db()

    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as test_client:
        test_client.test_log_dir = tmp_path / "logs"
        yield test_client
