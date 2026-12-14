import os
import copy
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import bcrypt
from fastapi.testclient import TestClient
from fastapi import HTTPException
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, MetaData, String, Table, Text, UniqueConstraint, create_engine, event, inspect, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.exc import OperationalError
from werkzeug.security import check_password_hash, generate_password_hash

from database import Base, get_db
from main import app
from models.game_profile import GamePinThrottle, GameProfile, GameStepBudget
from models.user import User


fixture = MetaData()
fixture_students = Table(
    "students", fixture,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(100), nullable=False),
    Column("access_code", String(12), unique=True),
)
fixture_credentials = Table(
    "student_credentials", fixture,
    Column("id", Integer, primary_key=True),
    Column("student_id", Integer, ForeignKey("students.id"), nullable=False, unique=True),
    Column("pin_hash", String(255), nullable=False),
    Column("pin_encrypted", String),
)
fixture_grumpis = Table(
    "grumpis", fixture,
    Column("id", Integer, primary_key=True),
    Column("trainer_id", Integer),
    Column("nombre", String(50), nullable=False),
    Column("ps", Integer, nullable=False),
    Column("n_grumpidex", String(10), nullable=False, unique=True),
    Column("clase", String(20), nullable=False),
    Column("img_general", String(255)),
    Column("img_conseguir", String(255)),
    Column("descripcion", Text),
    Column("ciclo1", Text),
    Column("ciclo2", Text),
    Column("ciclo3", Text),
    Column("ataques", JSON, nullable=False),
    Column("tipo", String(20), nullable=False),
)
fixture_collection = Table(
    "student_grumpis", fixture,
    Column("id", Integer, primary_key=True),
    Column("student_id", Integer, ForeignKey("students.id"), nullable=False),
    Column("grumpi_id", Integer, ForeignKey("grumpis.id"), nullable=False),
    Column("acquired_at", DateTime, nullable=True),
    UniqueConstraint("student_id", "grumpi_id"),
)


class GameIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"GAME_AUTH_SECRET": "test-secret-with-at-least-32-bytes-long"})
        self.env.start()
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        event.listen(self.engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
        fixture.create_all(self.engine)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine)
        with self.engine.begin() as connection:
            connection.execute(fixture_students.insert(), [
                {"id": 1, "nombre": "Alumno A", "access_code": "code-a"},
                {"id": 2, "nombre": "Alumno B", "access_code": "code-b"},
            ])
            connection.execute(fixture_grumpis.insert(), [
                {"id": 42, "n_grumpidex": "001", "nombre": "Prueba", "ps": 50, "clase": "basico", "ataques": [{"nombre": "Ataque", "efecto": "10 daño"}, {"nombre": "Curar", "dano": 0, "efecto": "cura 10"}], "tipo": "agua", "img_general": "assets/imagen.png"},
                {"id": 7, "n_grumpidex": "E1", "nombre": "Extra", "ps": 70, "clase": "basico", "ataques": [], "tipo": "fuego", "img_general": None},
                {"id": 77, "n_grumpidex": "002", "nombre": "Segundo", "ps": 60, "clase": "basico", "ataques": [], "tipo": "agua", "img_general": None},
            ])
            connection.execute(fixture_collection.insert(), {"student_id": 1, "grumpi_id": 42})

        def override_db():
            with self.sessions() as session:
                yield session

        app.dependency_overrides[get_db] = override_db
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.pop(get_db, None)
        self.engine.dispose()
        self.env.stop()

    def setup_player(self, code="code-a", pin="0123"):
        return self.client.post("/auth/setup-pin", json={"code": code, "pin": pin})

    def test_setup_login_and_shared_collection(self):
        self.assertEqual(self.client.post("/auth/check-code", json={"code": "missing"}).status_code, 404)
        self.assertEqual(self.client.post("/auth/check-code", json={"code": "code-a"}).json(), {
            "name": "Alumno A", "status": "setup_pin",
        })
        for pin in ("123", "12345", "１２３４", "123\n", 1234):
            invalid = self.setup_player(pin=pin)
            self.assertEqual(invalid.status_code, 422)
            self.assertNotIn("input", invalid.json()["detail"][0])

        response = self.setup_player()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["student_id"], data["unlocked_grumpis"], data["level"]), (1, [42], 1))
        card = data["grumpis"][0]
        self.assertEqual((card["id"], card["nombre"], card["ps"], card["PS"], card["img_general"], card["tipo"]), (42, "Prueba", 50, 50, "assets/imagen.png", "agua"))
        self.assertEqual(card["ataques"], [{"nombre": "Ataque", "efecto": "10 daño"}, {"nombre": "Curar", "dano": 0, "efecto": "cura 10"}])
        self.assertNotIn("pin_hash", data)
        self.assertEqual(data["token_type"], "Bearer")
        with self.sessions() as session:
            pin_hash = session.execute(select(fixture_credentials.c.pin_hash).where(fixture_credentials.c.student_id == 1)).scalar_one()
            self.assertTrue(pin_hash.startswith("scrypt:"))
            self.assertTrue(check_password_hash(pin_hash, "0123"))

        self.assertEqual(self.client.post("/auth/check-code", json={"code": "code-a"}).json()["status"], "require_pin")
        self.assertEqual(self.setup_player().status_code, 409)
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "9999"}).status_code, 401)
        login = self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "0123"})
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["unlocked_grumpis"], [42])
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.client.get("/user/collection/1", headers=headers).json()["unlocked_grumpis"], [42])
        self.assertEqual(self.client.get("/user/collection/2", headers=headers).status_code, 403)
        self.assertEqual(self.client.get("/user/collection/1").status_code, 401)
        self.assertEqual(self.client.get("/user/collection/1", headers={"Authorization": "Bearer invalid"}).status_code, 401)
        with patch("services.game_auth.TOKEN_MAX_AGE", -1):
            self.assertEqual(self.client.get("/user/collection/1", headers=headers).status_code, 401)
        with self.sessions() as session:
            session.execute(update(fixture_credentials).where(fixture_credentials.c.student_id == 1).values(
                pin_hash=generate_password_hash("4567", method="scrypt")))
            session.commit()
        self.assertEqual(self.client.get("/user/collection/1", headers=headers).status_code, 401)
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "4567"}).status_code, 200)

    def test_setup_existing_profile_without_pin_and_missing_secret(self):
        with self.sessions() as session:
            session.add(GameProfile(student_id=1, xp=25))
            session.commit()
        self.assertEqual(self.client.post("/auth/check-code", json={"code": "code-a"}).json()["status"], "setup_pin")
        with patch.dict(os.environ, {"GAME_AUTH_SECRET": ""}):
            self.assertEqual(self.setup_player().status_code, 503)
        with self.sessions() as session:
            self.assertIsNone(session.execute(select(fixture_credentials.c.id)).first())
        self.assertEqual(self.setup_player().json()["xp"], 25)
        self.assertEqual(self.setup_player().status_code, 409)

    def test_pin_attempt_limit_and_expiry(self):
        self.setup_player()
        for _ in range(5):
            self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "9999"}).status_code, 401)
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "0123"}).status_code, 429)
        with self.sessions() as session:
            session.execute(update(GamePinThrottle).values(window_started_at=datetime.now(timezone.utc) - timedelta(minutes=16)))
            session.commit()
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "0123"}).status_code, 200)
        with self.sessions() as session:
            self.assertIsNone(session.get(GamePinThrottle, 1))

    def test_existing_grumpiapp_pin_creates_profile_only_after_success(self):
        with self.sessions() as session:
            session.execute(fixture_credentials.insert().values(student_id=1, pin_hash=generate_password_hash("0456", method="scrypt")))
            session.commit()
        self.assertEqual(self.client.post("/auth/check-code", json={"code": " code-a "}).json()["status"], "require_pin")
        for _ in range(5):
            self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "9999"}).status_code, 401)
        with self.sessions() as session:
            self.assertIsNone(session.get(GameProfile, 1))
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "0456"}).status_code, 429)
        with self.sessions() as session:
            session.execute(update(GamePinThrottle).values(window_started_at=datetime.now(timezone.utc) - timedelta(minutes=16)))
            session.commit()
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "0456"}).status_code, 200)
        with self.sessions() as session:
            self.assertEqual(session.get(GameProfile, 1).pin_hash, session.execute(select(fixture_credentials.c.pin_hash).where(fixture_credentials.c.student_id == 1)).scalar_one())

    def test_bcrypt_in_shared_credentials(self):
        pin_hash = bcrypt.hashpw(b"0123", bcrypt.gensalt()).decode("ascii")
        with self.sessions() as session:
            session.execute(fixture_credentials.insert().values(student_id=1, pin_hash=pin_hash))
            session.commit()
        self.assertEqual(self.client.post("/auth/check-code", json={"code": "code-a"}).json()["status"], "require_pin")
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "code-a", "pin": "0123"}).status_code, 200)

    def test_setup_fills_empty_shared_credential_and_clears_stale_encrypted_pin(self):
        with self.sessions() as session:
            session.execute(fixture_credentials.insert().values(student_id=1, pin_hash="", pin_encrypted="old"))
            session.commit()
        self.assertEqual(self.client.post("/auth/check-code", json={"code": "code-a"}).json()["status"], "setup_pin")
        self.assertEqual(self.setup_player().status_code, 200)
        with self.sessions() as session:
            credential = session.execute(select(fixture_credentials.c.pin_hash, fixture_credentials.c.pin_encrypted)).one()
            self.assertTrue(check_password_hash(credential.pin_hash, "0123"))
            self.assertIsNone(credential.pin_encrypted)

    def test_codes_are_case_sensitive_and_only_trim_outer_whitespace(self):
        with self.sessions() as session:
            session.execute(update(fixture_students).where(fixture_students.c.id == 1).values(access_code="JqW7QjzaSHM"))
            session.execute(update(fixture_students).where(fixture_students.c.id == 2).values(access_code="jqW7QjzaSHM"))
            session.execute(fixture_credentials.insert().values(student_id=1, pin_hash=generate_password_hash("0123", method="scrypt")))
            session.commit()
        self.assertEqual(self.client.post("/auth/check-code", json={"code": " \tJqW7QjzaSHM \n"}).json(), {"name": "Alumno A", "status": "require_pin"})
        self.assertEqual(self.client.post("/auth/check-code", json={"code": "jqW7QjzaSHM"}).json(), {"name": "Alumno B", "status": "setup_pin"})
        for code in ("JQW7QJZASHM", "JqW7 QjzaSHM", "6445", " "):
            self.assertEqual(self.client.post("/auth/check-code", json={"code": code}).status_code, 404)
        self.assertEqual(self.client.post("/auth/setup-pin", json={"code": "JQW7QJZASHM", "pin": "0123"}).status_code, 404)
        self.assertEqual(self.client.post("/auth/login-pin", json={"code": "JQW7QJZASHM", "pin": "0123"}).status_code, 401)
        login = self.client.post("/auth/login-pin", json={"code": " JqW7QjzaSHM ", "pin": "0123"})
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.json()["student_id"], 1)
        self.assertEqual(login.json()["unlocked_grumpis"], [42])

    def test_game_endpoints_use_owner_and_shared_ids(self):
        token = self.setup_player().json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(self.client.post("/user/favorite", json={"student_id": 2, "grumpi_id": 42}, headers=headers).status_code, 403)
        self.assertEqual(self.client.post("/user/favorite", json={"student_id": 1, "grumpi_id": 7}, headers=headers).status_code, 400)
        self.assertEqual(self.client.post("/user/favorite", json={"student_id": 1, "grumpi_id": 42}, headers=headers).status_code, 200)
        self.assertEqual(self.client.post("/user/add-grumpi", json={"student_id": 1, "grumpi_id": 7}, headers=headers).status_code, 422)
        with patch("services.game_service.choose_pack_grumpi", return_value=77):
            opened = self.client.post("/user/add-grumpi", json={"student_id": 1}, headers=headers)
        self.assertEqual(opened.status_code, 200)
        self.assertEqual(opened.json()["unlocked_grumpis"], [42, 77])
        self.assertEqual(opened.json()["opened_grumpi_id"], 77)
        self.assertEqual(self.client.post("/user/add-grumpi", json={"student_id": 1}, headers=headers).status_code, 429)
        with self.sessions() as session:
            session.execute(update(GameProfile).where(GameProfile.student_id == 1).values(last_pack_opened_at=datetime.now(timezone.utc) - timedelta(hours=25)))
            session.commit()
        with patch("services.game_service.choose_pack_grumpi", return_value=77):
            repeated = self.client.post("/user/add-grumpi", json={"student_id": 1}, headers=headers)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(repeated.json()["unlocked_grumpis"], [42, 77])
        source = str(uuid4())
        self.assertEqual(self.client.patch("/user/update-steps", json={"student_id": 1, "source_id": source, "total_steps": -1}, headers=headers).status_code, 422)
        self.assertEqual(self.client.patch("/user/update-steps", json={"student_id": 1, "source_id": source, "total_steps": 0}, headers=headers).status_code, 200)
        steps = self.client.patch("/user/update-steps", json={"student_id": 1, "source_id": source, "total_steps": 500}, headers=headers)
        self.assertEqual((steps.json()["total_steps"], steps.json()["xp"]), (500, 5))
        self.assertEqual(self.client.post("/update-battle-stats/1?result=win", headers=headers).status_code, 410)
        profile = self.client.get("/user/collection/1", headers=headers).json()
        self.assertEqual((profile["battles_won"], profile["xp"], profile["favorite_grumpi_id"]), (0, 5, 42))
        with self.sessions() as session:
            self.assertEqual(session.execute(select(fixture_collection.c.grumpi_id).where(fixture_collection.c.student_id == 1).order_by(fixture_collection.c.id)).scalars().all(), [42, 77])
            self.assertIsNotNone(session.execute(select(fixture_collection.c.acquired_at).where(fixture_collection.c.grumpi_id == 77)).scalar_one())

    def test_pack_selection_excludes_non_game_entries(self):
        from services.game_service import choose_pack_grumpi

        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        with self.sessions() as session:
            session.execute(fixture_collection.delete())
            session.execute(fixture_grumpis.delete().where(fixture_grumpis.c.id.in_([42, 77])))
            session.commit()
            with self.assertRaises(HTTPException) as caught:
                choose_pack_grumpi(session)
            self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(self.client.post("/user/add-grumpi", json={"student_id": 1}, headers=headers).status_code, 503)
        with self.sessions() as session:
            self.assertIsNone(session.get(GameProfile, 1).last_pack_opened_at)

    def test_legacy_users_remain_and_cors_unchanged(self):
        with self.sessions() as session:
            session.add(User(username="legacy", hashed_password="legacy-hash"))
            session.commit()
            self.assertEqual(session.execute(select(User.username)).scalars().all(), ["legacy"])
        response = self.client.options("/auth/check-code", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        })
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:5173")

    def test_vercel_preview_cors_rejects_unrelated_origins(self):
        for origin, allowed in (
            ("https://preview-123.vercel.app", True),
            ("http://127.0.0.1:5173", True),
            ("https://preview.vercel.app.evil.example", False),
            ("https://evilvercel.app", False),
            ("http://preview.vercel.app", False),
        ):
            with self.subTest(origin=origin):
                response = self.client.options("/auth/check-code", headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "authorization,content-type",
                })
                self.assertEqual(response.status_code, 200 if allowed else 400)
                self.assertEqual(response.headers.get("access-control-allow-origin"), origin if allowed else None)

    def test_startup_creates_only_game_tables(self):
        from main import startup_event

        engine = create_engine("sqlite://")
        try:
            fixture.create_all(engine)
            with patch("main.engine", engine):
                startup_event()
            self.assertEqual(set(inspect(engine).get_table_names()), {
                "students", "student_credentials", "grumpis", "student_grumpis", "game_profiles", "game_auth_attempts", "game_battles", "game_step_sources", "game_step_budgets",
            })
        finally:
            engine.dispose()

    def test_step_sources_idempotency_rate_limit_and_account_isolation(self):
        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        other_headers = {"Authorization": f"Bearer {self.setup_player('code-b').json()['access_token']}"}
        source, other = str(uuid4()), str(uuid4())
        def send(sid, src, total, auth=headers):
            return self.client.patch("/user/update-steps", json={"student_id": sid, "source_id": src, "total_steps": total}, headers=auth)

        self.assertEqual(send(1, source, 1).status_code, 409)
        self.assertEqual(send(1, source, 0).status_code, 200)
        first = send(1, source, 499)
        self.assertEqual((first.json()["total_steps"], first.json()["xp"]), (499, 4))
        with self.sessions() as session:
            budget = session.get(GameStepBudget, 1)
            budget.available = 60
            budget.updated_at = datetime.now(timezone.utc) + timedelta(minutes=5)
            session.commit()
        self.assertEqual(send(1, source, 499).json()["total_steps"], 499)
        self.assertEqual(send(1, source, 498).status_code, 409)
        self.assertEqual(send(2, source, 0, other_headers).status_code, 403)
        self.assertEqual(send(1, other, 0).status_code, 200)
        self.assertEqual(send(1, other, 2).status_code, 429)
        self.assertEqual(send(1, other, 1).json()["xp"], 5)
        self.assertEqual(send(1, source, 500).status_code, 429)
        with self.sessions() as session:
            budget = session.get(GameStepBudget, 1)
            budget.updated_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            session.commit()
        resumed = send(1, source, 600)
        self.assertEqual((resumed.json()["total_steps"], resumed.json()["xp"]), (601, 6))
        self.assertTrue(resumed.json()["pack_ready"])
        self.assertEqual(resumed.json()["xp_to_next_level"], 994)
        self.assertEqual(send(2, other, 0, headers).status_code, 403)

    def test_battle_validation_and_recoverable_turns(self):
        from models.battle import GameBattle

        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        body = {"student_id": 1, "grumpi_ids": [42, 7, 77]}
        missing = self.client.post("/battle/start", json=body, headers=headers)
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.json()["detail"], "Necesitas al menos 3 Grumpis en tu colección para poder combatir")
        with self.sessions() as session:
            session.execute(fixture_collection.insert(), [{"student_id": 1, "grumpi_id": 7}, {"student_id": 1, "grumpi_id": 77}])
            session.commit()
        for ids in ([42, 42, 7], [42, 7, 999]):
            self.assertEqual(self.client.post("/battle/start", json={**body, "grumpi_ids": ids}, headers=headers).status_code, 400)
        self.assertEqual(self.client.post("/battle/start", json={**body, "student_id": 2}, headers=headers).status_code, 403)
        started = self.client.post("/battle/start", json=body, headers=headers)
        self.assertEqual(started.status_code, 200)
        state = started.json()
        battle_id = state["battle_id"]
        self.assertEqual((state["player"][0]["img_general"], state["player"][0]["image_url"]), ("/assets/imagen.png", "/assets/imagen.png"))
        self.assertEqual([a["damage"] for a in state["player"][1]["ataques"]], [7, 14])
        self.assertEqual(state["player"][0]["ataques"][1], {"nombre": "Curar", "tipo": "agua", "damage": 0, "dano": 0, "efecto": "cura 10"})
        other_headers = {"Authorization": f"Bearer {self.setup_player('code-b').json()['access_token']}"}
        self.assertEqual(self.client.get(f"/battle/{battle_id}", headers=other_headers).status_code, 404)
        self.assertEqual(self.client.post(f"/battle/{battle_id}/turn", json={"version": 0, "attack_index": 99}, headers=headers).status_code, 400)
        with self.sessions() as session:
            battle = session.get(GameBattle, battle_id)
            state = copy.deepcopy(battle.state)
            for rival in state["opponent"]:
                rival["hp"] = 1
            battle.state = state
            session.commit()
        for version in range(3):
            if version == 2:
                with patch("services.battle.apply_battle_reward", side_effect=RuntimeError("reward failed")):
                    with self.assertRaises(RuntimeError):
                        self.client.post(f"/battle/{battle_id}/turn", json={"version": version, "attack_index": 0}, headers=headers)
                self.assertEqual(self.client.get(f"/battle/{battle_id}", headers=headers).json()["version"], version)
            result = self.client.post(f"/battle/{battle_id}/turn", json={"version": version, "attack_index": 0}, headers=headers)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()["player"][0]["image_url"], "/assets/imagen.png")
            self.assertEqual(result.json()["version"], version + 1)
            self.assertEqual(self.client.post(f"/battle/{battle_id}/turn", json={"version": version, "attack_index": 0}, headers=headers).status_code, 409)
        self.assertEqual(result.json()["status"], "win")
        self.assertEqual(self.client.get(f"/battle/{battle_id}", headers=headers).json(), result.json())
        profile = self.client.get("/user/collection/1", headers=headers).json()
        self.assertEqual((profile["battles_won"], profile["battles_lost"], profile["xp"]), (1, 0, 100))

    def test_battle_loss_rewards_once_and_level_up(self):
        from models.battle import GameBattle

        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        with self.sessions() as session:
            session.execute(fixture_collection.insert(), [{"student_id": 1, "grumpi_id": 7}, {"student_id": 1, "grumpi_id": 77}])
            session.execute(update(GameProfile).where(GameProfile.student_id == 1).values(xp=990))
            session.commit()
        result = self.client.post("/battle/start", json={"student_id": 1, "grumpi_ids": [42, 7, 77]}, headers=headers).json()
        battle_id = result["battle_id"]
        with self.sessions() as session:
            battle = session.get(GameBattle, battle_id)
            state = copy.deepcopy(battle.state)
            for player in state["player"]:
                player["hp"] = 1
            battle.state = state
            session.commit()
        version = 0
        for index in range(3):
            result = self.client.post(f"/battle/{battle_id}/turn", json={"version": version, "attack_index": 0}, headers=headers)
            self.assertEqual(result.status_code, 200)
            version += 1
            if index < 2:
                self.assertTrue(result.json()["requires_switch"])
                switched = self.client.post(f"/battle/{battle_id}/turn", json={"version": version, "action": "switch", "target_index": index + 1}, headers=headers)
                self.assertEqual(switched.status_code, 200)
                self.assertEqual(len(switched.json()["last_turn"]), 1)
                version += 1
        self.assertEqual(result.json()["status"], "loss")
        self.assertEqual(self.client.post(f"/battle/{battle_id}/turn", json={"version": version, "attack_index": 0}, headers=headers).status_code, 409)
        profile = self.client.get("/user/collection/1", headers=headers).json()
        self.assertEqual((profile["battles_won"], profile["battles_lost"], profile["xp"], profile["level"]), (0, 1, 10, 2))

    def test_attack_parsing_and_type_advantages(self):
        from services.battle import damage, parse_attacks

        self.assertEqual([item["damage"] for item in parse_attacks(None, "Agua", 50)], [5, 10])
        self.assertEqual(len(parse_attacks("[]", "Agua", 50)), 2)
        attacks = parse_attacks('[{"nombre":"Llama","efecto":"20 daño","tipo":"Fuego"},{"nombre":"Otro","dano":10}]', "Normal", 50)
        self.assertEqual(damage(attacks[0], {"tipo": "Vida"}), 30)
        self.assertEqual(damage(attacks[0], {"tipo": "Agua"}), 10)
        self.assertEqual(damage(attacks[0], {"tipo": "Normal"}), 20)
        self.assertEqual(damage({"tipo": "Luz", "damage": 10}, {"tipo": "Oscuridad"}), 15)
        text = "Llama | 20 | Fuego | quema\nAgua | 5 | Agua | cura 10"
        self.assertEqual(parse_attacks(text, "Normal", 50)[1]["efecto"], "cura 10")
        for malformed in ("not json", "{}", '[{"nombre":"Ataque","efecto":"cura 10"}]', '[{"nombre":"A","efecto":"cura todo"},{"nombre":"B","dano":1}]'):
            with self.assertRaises(HTTPException):
                parse_attacks(malformed, "Agua", 50)

    def test_battle_effects_and_legacy_snapshot(self):
        from services.battle import strike, upgrade_state

        def attack(name, effect, amount=10):
            return {"nombre": name, "tipo": "Normal", "damage": amount, "efecto": effect}
        def card(hp, attacks):
            return {"hp": hp, "ps": 50, "tipo": "Normal", "img_general": "assets/a.png", "ataques": attacks}
        state = {"player": [card(20, [attack("Absorber", "robo de vida + cura 5 + bonificación elemental x2")])],
                 "opponent": [card(50, [attack("Fuego", "quema")])],
                 "player_active": 0, "opponent_active": 0, "last_turn": []}
        state = upgrade_state(state)
        self.assertEqual(state["player"][0]["image_url"], "/assets/a.png")
        self.assertEqual(state["player"][0]["ataques"][0]["dano"], 10)
        strike(state, "player", "opponent", 0)
        self.assertEqual((state["player"][0]["hp"], state["opponent"][0]["hp"]), (35, 30))
        self.assertIn("Robo de vida", state["last_turn"][-1]["detail"])
        strike(state, "opponent", "player", 0)
        self.assertIn("quemadura", state["last_turn"][-1]["detail"])
        state["player"][0]["ataques"][0] = attack("Paralizar", "paraliza al objetivo")
        strike(state, "player", "opponent", 0)
        self.assertEqual(state["player"][0]["hp"], 10)
        self.assertIn("Quemadura", state["last_turn"][-2]["detail"])
        strike(state, "opponent", "player", 0)
        self.assertIn("parálisis", state["last_turn"][-1]["detail"])
        strike(state, "player", "opponent", 0)
        self.assertEqual(state["player_active"], 0)
        self.assertEqual(state["last_turn"][-1]["damage"], 10)

    def test_burn_expires_and_healing_is_capped(self):
        from services.battle import strike
        player = {"hp": 49, "ps": 50, "tipo": "Normal", "ataques": [
            {"nombre": "Curar", "tipo": "Normal", "damage": 0, "efecto": "cura 30"},
        ]}
        opponent = {"hp": 100, "ps": 100, "tipo": "Normal", "effects": {"burn_turns": 3}, "ataques": [
            {"nombre": "Golpe", "tipo": "Normal", "damage": 1, "efecto": ""},
        ]}
        state = {"player": [player], "opponent": [opponent], "player_active": 0, "opponent_active": 0, "last_turn": []}
        strike(state, "player", "opponent", 0)
        self.assertEqual(player["hp"], 50)
        self.assertIn("recupera 1 PS", state["last_turn"][-1]["detail"])
        for _ in range(4):
            strike(state, "opponent", "player", 0)
        self.assertEqual(opponent["hp"], 55)
        self.assertEqual(opponent["effects"]["burn_turns"], 0)
        self.assertEqual(len([event for event in state["last_turn"] if event["attack"] == "Quemadura"]), 3)

    def test_switch_turn_cost_validation_and_effectiveness(self):
        from models.battle import GameBattle
        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        with self.sessions() as session:
            session.execute(fixture_collection.insert(), [{"student_id": 1, "grumpi_id": 7}, {"student_id": 1, "grumpi_id": 77}])
            session.commit()
        state = self.client.post("/battle/start", json={"student_id": 1, "grumpi_ids": [42, 7, 77]}, headers=headers).json()
        battle_id = state["battle_id"]
        endpoint = f"/battle/{battle_id}/turn"
        for target in (0, 3):
            self.assertEqual(self.client.post(endpoint, json={"version": 0, "action": "switch", "target_index": target}, headers=headers).status_code, 400)
        self.assertEqual(self.client.post(endpoint, json={"version": 0, "action": "switch", "target_index": 1, "attack_index": 0}, headers=headers).status_code, 422)
        switched = self.client.post(endpoint, json={"version": 0, "action": "switch", "target_index": 1}, headers=headers)
        self.assertEqual(switched.status_code, 200)
        self.assertEqual(switched.json()["player_active"], 1)
        self.assertEqual([event["kind"] for event in switched.json()["last_turn"]], ["switch", "attack"])
        self.assertLess(switched.json()["player"][1]["hp"], state["player"][1]["hp"])
        self.assertEqual(self.client.post(endpoint, json={"version": 0, "action": "switch", "target_index": 2}, headers=headers).status_code, 409)
        with self.sessions() as session:
            battle = session.get(GameBattle, battle_id)
            snapshot = copy.deepcopy(battle.state)
            snapshot["player"][1]["hp"] = 0
            snapshot["opponent"][snapshot["opponent_active"]]["tipo"] = "Vida"
            battle.state = snapshot
            session.commit()
        self.assertEqual(self.client.post(endpoint, json={"version": 1, "attack_index": 0}, headers=headers).status_code, 409)
        self.assertEqual(self.client.post(endpoint, json={"version": 1, "action": "switch", "target_index": 1}, headers=headers).status_code, 400)
        forced = self.client.post(endpoint, json={"version": 1, "action": "switch", "target_index": 2}, headers=headers)
        self.assertEqual(forced.status_code, 200)
        self.assertFalse(forced.json()["requires_switch"])
        self.assertEqual(len(forced.json()["last_turn"]), 1)
        with self.sessions() as session:
            battle = session.get(GameBattle, battle_id)
            snapshot = copy.deepcopy(battle.state)
            snapshot["player"][2]["ataques"][0]["tipo"] = "Fuego"
            battle.state = snapshot
            session.commit()
        attack = self.client.post(endpoint, json={"version": 2, "attack_index": 0}, headers=headers)
        self.assertEqual(attack.status_code, 200)
        event = attack.json()["last_turn"][0]
        self.assertEqual((event["target"], event["effectiveness"], event["critical"]), ("opponent", "super_effective", False))

    def test_unsupported_effect_does_not_consume_turn(self):
        from models.battle import GameBattle
        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        with self.sessions() as session:
            session.execute(fixture_collection.insert(), [{"student_id": 1, "grumpi_id": 7}, {"student_id": 1, "grumpi_id": 77}])
            session.commit()
        state = self.client.post("/battle/start", json={"student_id": 1, "grumpi_ids": [42, 7, 77]}, headers=headers).json()
        with self.sessions() as session:
            battle = session.get(GameBattle, state["battle_id"])
            snapshot = copy.deepcopy(battle.state)
            snapshot["player"][0]["ataques"][0]["efecto"] = "efecto desconocido"
            battle.state = snapshot
            session.commit()
        result = self.client.post(f"/battle/{state['battle_id']}/turn", json={"version": 0, "attack_index": 0}, headers=headers)
        self.assertEqual(result.status_code, 503)
        self.assertEqual(self.client.get(f"/battle/{state['battle_id']}", headers=headers).json()["version"], 0)

    def test_attack_effects_through_persisted_turns(self):
        from models.battle import GameBattle
        headers = {"Authorization": f"Bearer {self.setup_player().json()['access_token']}"}
        with self.sessions() as session:
            session.execute(fixture_collection.insert(), [{"student_id": 1, "grumpi_id": 7}, {"student_id": 1, "grumpi_id": 77}])
            session.execute(update(fixture_grumpis).where(fixture_grumpis.c.id == 42).values(ataques=[
                {"nombre": "Rayo", "dano": 10, "tipo": "Rayo", "efecto": "paraliza al objetivo"},
                {"nombre": "Curación", "dano": 0, "tipo": "Agua", "efecto": "cura 10"},
            ]))
            session.commit()
        response = self.client.post("/battle/start", json={"student_id": 1, "grumpi_ids": [42, 7, 77]}, headers=headers)
        self.assertEqual(response.status_code, 200)
        battle_id = response.json()["battle_id"]
        with self.sessions() as session:
            battle = session.get(GameBattle, battle_id)
            snapshot = copy.deepcopy(battle.state)
            snapshot["player"][0]["hp"] = 25
            battle.state = snapshot
            session.commit()
        first = self.client.post(f"/battle/{battle_id}/turn", json={"version": 0, "attack_index": 0}, headers=headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["player"][0]["hp"], 25)
        self.assertIn("parálisis", first.json()["last_turn"][1]["detail"])
        restored = self.client.get(f"/battle/{battle_id}", headers=headers)
        self.assertEqual(restored.json(), first.json())
        second = self.client.post(f"/battle/{battle_id}/turn", json={"version": 1, "attack_index": 1}, headers=headers)
        self.assertEqual(second.status_code, 200)
        self.assertIn("recupera 10 PS", second.json()["last_turn"][0]["detail"])
        self.assertEqual(second.json()["player"][0]["ataques"][1]["dano"], 0)

    def test_database_errors_log_trace_without_parameters(self):
        error = OperationalError("SELECT :code", {"code": "private-code"}, RuntimeError("private-code"))
        with patch("services.game_auth.find_student", side_effect=error):
            with self.assertLogs("main", level="ERROR") as captured:
                response = self.client.post("/auth/check-code", json={"code": "private-code"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Base de datos no disponible"})
        self.assertIn("OperationalError", captured.output[0])
        self.assertIn("RuntimeError", captured.output[0])
        self.assertIn("File ", captured.output[0])
        self.assertNotIn("private-code", captured.output[0])

    def test_startup_error_logs_trace(self):
        from main import startup_event

        with patch.object(Base.metadata, "create_all", side_effect=RuntimeError("private-detail")):
            with self.assertLogs("main", level="ERROR") as captured:
                startup_event()
        self.assertIn("RuntimeError", captured.output[0])
        self.assertIn("File ", captured.output[0])
        self.assertNotIn("private-detail", captured.output[0])


if __name__ == "__main__":
    unittest.main()
