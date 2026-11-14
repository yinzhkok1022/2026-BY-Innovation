from fastapi.testclient import TestClient
from app.main import app

def test_health():
    resp = TestClient(app).get("/api/health")
    assert resp.status_code == 200 and resp.json() == {"status": "ok"}
