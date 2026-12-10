from pathlib import Path
from fastapi.testclient import TestClient

import app.db
import app.main
from app.main import app as fastapi_app

client = TestClient(fastapi_app)
BASE_DIR = Path(__file__).resolve().parents[1]


def test_index_and_static_files():
    response = client.get("/")
    assert response.status_code == 200
    assert "Bubble Pop" in response.text
    assert (BASE_DIR / "app" / "static" / "index.html").exists()
    assert (BASE_DIR / "app" / "static" / "styles.css").exists()
    assert (BASE_DIR / "app" / "static" / "app.js").exists()


def test_health_ok_with_mock_db(monkeypatch):
    class DummyConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query):
            return 1

    monkeypatch.setattr(app.main, "connect", lambda: DummyConn())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_degraded_when_db_down(monkeypatch):
    def broken_connect():
        raise RuntimeError("PostgreSQL unreachable")

    monkeypatch.setattr(app.main, "connect", broken_connect)
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "degraded", "database": "unavailable"}


def test_create_score_trims_player_name(monkeypatch):
    saved_args = {}

    def fake_save_score(player_name, score, difficulty, bubbles_popped=0):
        saved_args["data"] = (player_name, score, difficulty, bubbles_popped)
        return (1, "10.12.2026 14:30")

    monkeypatch.setattr(app.main, "save_score", fake_save_score)
    response = client.post(
        "/api/scores",
        json={"player_name": "  Алексей  ", "score": 150, "difficulty": "Средний", "bubbles_popped": 15},
    )
    assert response.status_code == 201
    assert response.json()["player_name"] == "Алексей"
    assert response.json()["bubbles_popped"] == 15
    assert saved_args["data"] == ("Алексей", 150, "Средний", 15)


def test_create_score_rejects_invalid_input():
    bad_payloads = [
        {"player_name": "   ", "score": 100, "difficulty": "Легко"},
        {"player_name": "Иван", "score": 100, "difficulty": "Невозможный"},
        {"player_name": "Иван", "score": -10, "difficulty": "Легко"},
        {"player_name": "Иван", "score": 100, "difficulty": "Легко", "bubbles_popped": -1},
    ]
    for payload in bad_payloads:
        response = client.post("/api/scores", json=payload)
        assert response.status_code == 422


def test_get_scores_returns_503_on_db_error(monkeypatch):
    def broken_scores():
        raise RuntimeError("DB connection lost")

    monkeypatch.setattr(app.main, "get_scores", broken_scores)
    response = client.get("/api/scores")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable"


def test_connect_reads_env_variables(monkeypatch):
    captured = {}

    def fake_psycopg_connect(**kwargs):
        captured.update(kwargs)
        return "mock_connection"

    monkeypatch.setenv("DB_HOST", "db-test-host")
    monkeypatch.setenv("DB_PORT", "5433")
    monkeypatch.setenv("DB_NAME", "bubble_test")
    monkeypatch.setenv("DB_USER", "test_user")
    monkeypatch.setenv("DB_PASSWORD", "test_pass")
    monkeypatch.setattr(app.db.psycopg, "connect", fake_psycopg_connect)

    result = app.db.connect()
    assert result == "mock_connection"
    assert captured == {
        "host": "db-test-host",
        "port": 5433,
        "dbname": "bubble_test",
        "user": "test_user",
        "password": "test_pass",
    }


def test_get_scores_maps_tuples_to_dicts(monkeypatch):
    class FakeCursor:
        def fetchall(self):
            return [(1, "Мария", 240, "Сложно", 24, "10.12.2026 15:00")]

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params):
            assert params == (5,)
            return FakeCursor()

    monkeypatch.setattr(app.db, "connect", lambda: FakeConn())
    rows = app.db.get_scores(limit=5)
    assert rows == [
        {
            "id": 1,
            "player_name": "Мария",
            "score": 240,
            "difficulty": "Сложно",
            "bubbles_popped": 24,
            "created_at": "10.12.2026 15:00",
        }
    ]
