from fastapi.testclient import TestClient

from app.config import Settings
from app.database import make_engine
from app.main import create_app


def test_system_endpoints_and_enabled_application_features(database):
    engine, _, _ = database
    with TestClient(create_app(Settings(str(engine.url)), engine)) as client:
        assert client.get("/api/v1/health").json()["status"] == "ok"
        assert client.get("/api/v1/ready").status_code == 200
        capabilities = client.get("/api/v1/capabilities").json()
        assert capabilities["languages"] == ["ar", "en"]
        assert not capabilities["authentication_enabled"]
        assert not capabilities["manual_status_enabled"]
        assert capabilities["upload_enabled"] and capabilities["export_enabled"]
        assert client.post("/api/v1/imports/preview").status_code == 422


def test_uninitialized_database_returns_safe_error(tmp_path):
    url = "sqlite:///" + str(tmp_path / "uninitialized.db")
    engine = make_engine(url)
    try:
        with TestClient(create_app(Settings(url), engine)) as client:
            response = client.get("/api/v1/ready")
            assert response.status_code == 503
            assert response.json() == {"detail": {"code": "database_unavailable"}}
            assert "SELECT" not in response.text
    finally:
        engine.dispose()
