import os
import tempfile
from pathlib import Path

import pytest

# Use an isolated temporary SQLite DB for tests — never touch production or demo DB
_tmpdir = tempfile.mkdtemp(prefix="sm_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmpdir) / 'test_live.db'}"
os.environ["DEMO_DATABASE_URL"] = f"sqlite:///{Path(_tmpdir) / 'test_demo.db'}"
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["ENABLE_BACKGROUND_TIMER"] = "false"
os.environ["JWT_SECRET"] = "test-secret-key-for-stack-market-pytest-suite"
os.environ["MODERATOR_PASSWORD_A"] = "Mod@GroupA2026"
os.environ["MODERATOR_PASSWORD_B"] = "Mod@GroupB2026"
os.environ["MODERATOR_PASSWORD_C"] = "Mod@GroupC2026"
os.environ["MODERATOR_PASSWORD_D"] = "Mod@GroupD2026"

from app.config import get_settings

get_settings.cache_clear()

from fastapi.testclient import TestClient

from app.database import SessionLocal, init_db
from app.main import app
from app.rate_limit import rate_limiter
from app.seed import seed_core_data


@pytest.fixture(scope="session")
def client():
    init_db()
    db = SessionLocal()
    try:
        seed_core_data(db)
    finally:
        db.close()
    rate_limiter.reset()
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def admin_headers(client):
    res = client.post(
        "/api/auth/admin/login",
        json={"username": "admin", "password": get_settings().ADMIN_PASSWORD},
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
