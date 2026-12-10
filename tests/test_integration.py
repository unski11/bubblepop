import os
import re
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.db import connect, init_db
from app.main import app as fastapi_app

client = TestClient(fastapi_app)


@pytest.fixture(autouse=True)
def clean_test_db():
    db_name = os.getenv("DB_NAME", "")
    assert "test" in db_name, "Интеграционные тесты должны запускаться только на тестовой БД!"
    init_db()
    with connect() as conn:
        conn.execute("TRUNCATE TABLE scores RESTART IDENTITY;")
    yield


# 9. Интеграционный тест: сохранение результатов через API и сортировка лидеров по убыванию очков
def test_create_and_fetch_leaderboard_sorted():
    players = [
        {"player_name": "Игрок1", "score": 80, "difficulty": "Легко"},
        {"player_name": "Игрок2", "score": 250, "difficulty": "Сложно"},
        {"player_name": "Игрок3", "score": 140, "difficulty": "Средний"},
    ]
    for p in players:
        resp = client.post("/api/scores", json=p)
        assert resp.status_code == 201

    board = client.get("/api/scores")
    assert board.status_code == 200
    data = board.json()
    assert [item["score"] for item in data] == [250, 140, 80]
    assert re.match(r"^\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}$", data[0]["created_at"])


# 10. Интеграционный тест: ограничение таблицы рекордов 10 лучшими записями
def test_leaderboard_returns_top_10_only():
    for i in range(1, 13):
        resp = client.post(
            "/api/scores",
            json={"player_name": f"User{i}", "score": i * 10, "difficulty": "Легко"},
        )
        assert resp.status_code == 201

    board = client.get("/api/scores").json()
    assert len(board) == 10
    assert board[0]["score"] == 120
    assert board[-1]["score"] == 30


# 11. Интеграционный тест: защита от SQL-инъекций и работа CHECK-ограничений PostgreSQL
def test_sql_injection_safe_and_db_check_constraint():
    inj_name = "Robert'); DROP TABLE scores;--"
    resp = client.post(
        "/api/scores",
        json={"player_name": inj_name, "score": 90, "difficulty": "Средний"},
    )
    assert resp.status_code == 201

    board = client.get("/api/scores").json()
    assert len(board) == 1
    assert board[0]["player_name"] == inj_name

    with pytest.raises(psycopg.errors.CheckViolation):
        with connect() as conn:
            conn.execute(
                "INSERT INTO scores (player_name, score, difficulty) VALUES (%s, %s, %s)",
                ("Нарушитель", -5, "Легко"),
            )


# 12. Интеграционный тест: эндпоинт общей статистики сыгранных матчей и лучшего рекорда
def test_scores_statistics_endpoint():
    empty_stats = client.get("/api/scores/stats")
    assert empty_stats.status_code == 200
    assert empty_stats.json() == {"total_games": 0, "best_score": 0}

    client.post("/api/scores", json={"player_name": "Аня", "score": 90, "difficulty": "Легко"})
    client.post("/api/scores", json={"player_name": "Борис", "score": 310, "difficulty": "Сложно"})

    stats = client.get("/api/scores/stats")
    assert stats.status_code == 200
    assert stats.json() == {"total_games": 2, "best_score": 310}
