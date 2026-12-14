import asyncio
import json
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app
from models.user import User


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()

        def override_db():
            yield self.session

        app.dependency_overrides[get_db] = override_db

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        self.session.close()
        self.engine.dispose()

    def request_leaderboard(self):
        messages = []
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/leaderboard",
            "raw_path": b"/leaderboard",
            "query_string": b"",
            "root_path": "",
            "headers": [],
            "server": ("testserver", 80),
            "client": ("testclient", 1234),
        }

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            messages.append(message)

        asyncio.run(app(scope, receive, send))
        status = next(message["status"] for message in messages if message["type"] == "http.response.start")
        body = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
        return status, json.loads(body)

    def test_order_and_public_fields(self):
        self.session.add_all([
            User(id=3, username="empate_segundo", hashed_password="secret", level=3, battles_won=4),
            User(id=1, username="empate_primero", hashed_password="secret", level=3, battles_won=4),
            User(id=2, username="mas_victorias", hashed_password="secret", level=3, battles_won=8),
            User(id=4, username="mas_nivel", hashed_password="secret", level=4, battles_won=0),
            User(id=5, username="menos_nivel", hashed_password="secret", level=2, battles_won=100),
        ])
        self.session.commit()

        status, body = self.request_leaderboard()

        self.assertEqual(status, 200)
        self.assertEqual(body, [
            {"username": "mas_nivel", "level": 4, "battles_won": 0},
            {"username": "mas_victorias", "level": 3, "battles_won": 8},
            {"username": "empate_primero", "level": 3, "battles_won": 4},
            {"username": "empate_segundo", "level": 3, "battles_won": 4},
            {"username": "menos_nivel", "level": 2, "battles_won": 100},
        ])

    def test_empty_leaderboard(self):
        self.assertEqual(self.request_leaderboard(), (200, []))

    def test_database_failure_is_reported(self):
        with patch("main.userServices.get_leaderboard", side_effect=SQLAlchemyError("database unavailable")):
            with self.assertLogs("main", level="ERROR"):
                status, body = self.request_leaderboard()

        self.assertEqual(status, 503)
        self.assertEqual(body, {"detail": "No se pudo consultar la clasificación"})


if __name__ == "__main__":
    unittest.main()
