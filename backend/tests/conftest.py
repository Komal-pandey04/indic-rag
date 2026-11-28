import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="indigrag-test-")
os.environ.update({
    "ENV": "test", "DATABASE_URL": f"sqlite:///{_tmp}/test.db", "LOCAL_STORAGE_DIR": f"{_tmp}/files", "QDRANT_PATH": ":memory:",
    "EMBEDDING_PROVIDER": "hashing", "LLM_PROVIDER": "extractive", "GEMINI_API_KEY": "", "SECRET_KEY": "test-secret",
    "RATE_LIMIT_CHAT_PER_MIN": "1000", "RATE_LIMIT_UPLOAD_PER_MIN": "1000", "RATE_LIMIT_AUTH_PER_MIN": "1000",
})

import time  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.create_all(engine)
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def register(client, email="a@example.com", name="Test"):
    r = client.post("/api/auth/register", json={"email": email, "password": "password123", "name": name})
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def upload_and_wait(client, headers, pdf: bytes, name="doc.pdf", timeout=60):
    r = client.post("/api/documents/upload", headers=headers, files=[("files", (name, pdf, "application/pdf"))])
    assert r.status_code == 202, r.text
    did = r.json()[0]["id"]
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = client.get(f"/api/documents/{did}/status", headers=headers).json()
        if st["status"] in ("indexed", "failed"):
            return did, st
        time.sleep(0.3)
    raise AssertionError("processing timed out")
