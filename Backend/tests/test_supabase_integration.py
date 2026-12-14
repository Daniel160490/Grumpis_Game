"""Opt-in integration tests. All writes are rolled back in one outer transaction."""

import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import Integer, String, Text, exists, func, inspect, select, text
from sqlalchemy.orm import Session, aliased
from werkzeug.security import generate_password_hash

from database import engine, get_db
from main import app
from models.battle import GameBattle
from models.game_profile import GamePinThrottle, GameProfile, GameStepSource, GameStepBudget
from models.shared import grumpis, student_credentials, student_grumpis, students


@unittest.skipUnless(os.environ.get("RUN_SUPABASE_INTEGRATION") == "1", "Set RUN_SUPABASE_INTEGRATION=1 to test the configured PostgreSQL database")
class SupabaseIntegrationTests(unittest.TestCase):
    def test_mapped_columns_match_database(self):
        self.assertEqual(engine.dialect.name, "postgresql", "The integration test requires PostgreSQL")
        inspector = inspect(engine)
        tables = [students, student_credentials, grumpis, student_grumpis, GameProfile.__table__]
        if inspector.has_table(GamePinThrottle.__tablename__, schema="public"):
            tables.append(GamePinThrottle.__table__)
        for table in tables:
            with self.subTest(table=table.name):
                actual = {column["name"]: column for column in inspector.get_columns(table.name, schema="public")}
                for column in table.columns:
                    with self.subTest(column=column.name):
                        self.assertIn(column.name, actual)
                        db_column = actual[column.name]
                        self.assertEqual(column.type._type_affinity, db_column["type"]._type_affinity)
                        self.assertEqual(getattr(column.type, "length", None), getattr(db_column["type"], "length", None))
                        self.assertEqual(getattr(column.type, "timezone", None), getattr(db_column["type"], "timezone", None))
                        self.assertEqual(column.nullable, db_column["nullable"])
                        self.assertEqual(column.primary_key, db_column["name"] in inspector.get_pk_constraint(table.name, schema="public")["constrained_columns"])
                if table.name == "game_auth_attempts":
                    self.assertEqual(set(actual), {column.name for column in table.columns})

        credentials = {column["name"]: column for column in inspector.get_columns("student_credentials", schema="public")}
        self.assertEqual(set(credentials), {"id", "student_id", "pin_hash", "pin_encrypted"})
        for name, kind, length, nullable in (
            ("id", Integer, None, False),
            ("student_id", Integer, None, False),
            ("pin_hash", String, 255, False),
            ("pin_encrypted", Text, None, True),
        ):
            with self.subTest(table="student_credentials", column=name):
                self.assertEqual(credentials[name]["type"]._type_affinity, kind()._type_affinity)
                self.assertIsInstance(credentials[name]["type"], kind)
                self.assertEqual(getattr(credentials[name]["type"], "length", None), length)
                self.assertEqual(credentials[name]["nullable"], nullable)

    def test_existing_credential_check_code_read_only(self):
        connection = engine.connect()
        transaction = connection.begin()
        client = None
        try:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            student = connection.execute(
                select(students.c.access_code, students.c.nombre)
                .join(student_credentials, student_credentials.c.student_id == students.c.id)
                .where(students.c.access_code.is_not(None), student_credentials.c.pin_hash != "")
                .limit(1)
            ).first()
            if student is None:
                self.skipTest("No student with an existing credential")

            def override_db():
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_db] = override_db
            client = TestClient(app)
            response = client.post("/auth/check-code", json={"code": student.access_code})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["status"], "require_pin")
            self.assertTrue(response.json()["name"] == student.nombre)
        finally:
            if client is not None:
                client.close()
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()
            connection.close()

    def test_postgres_cycle_with_temporary_tables(self):
        self.assertEqual(engine.dialect.name, "postgresql", "The integration test requires PostgreSQL")
        connection = engine.connect()
        transaction = connection.begin()
        client = None
        try:
            for statement in (
                "CREATE TEMP TABLE students (id integer primary key, nombre varchar(100) not null, access_code varchar(12))",
                "CREATE TEMP TABLE student_credentials (id serial primary key, student_id integer not null unique references students(id), pin_hash varchar(255) not null, pin_encrypted text)",
                "CREATE TEMP TABLE grumpis (id integer primary key, trainer_id integer, nombre varchar(50) not null, ps integer not null, n_grumpidex varchar(10) not null, clase varchar(20) not null, img_general varchar(255), img_conseguir varchar(255), descripcion text, ciclo1 text, ciclo2 text, ciclo3 text, ataques json not null, tipo varchar(20) not null)",
                "CREATE TEMP TABLE student_grumpis (id serial primary key, student_id integer not null references students(id), grumpi_id integer not null references grumpis(id), acquired_at timestamp, unique(student_id, grumpi_id))",
                "CREATE TEMP TABLE game_profiles (student_id integer primary key references students(id), pin_hash varchar(255) not null, total_steps integer not null default 0, xp integer not null default 0, level integer not null default 1, battles_won integer not null default 0, battles_lost integer not null default 0, favorite_grumpi_id integer references grumpis(id), last_pack_opened_at timestamptz)",
                "CREATE TEMP TABLE game_auth_attempts (student_id integer primary key references students(id), attempts integer not null, window_started_at timestamptz not null)",
                "CREATE TEMP TABLE game_step_sources (source_id varchar(36) primary key, student_id integer not null references students(id), total integer not null)",
                "CREATE TEMP TABLE game_step_budgets (student_id integer primary key references students(id), available integer not null, updated_at timestamptz not null)",
                "CREATE TEMP TABLE game_battles (id varchar(36) primary key, student_id integer not null references students(id), version integer not null, status varchar(10) not null, state json not null)",
            ):
                connection.execute(text(statement))
            connection.execute(students.insert(), [
                {"id": 101, "nombre": "Prueba", "access_code": "GRU-6445"},
                {"id": 102, "nombre": "Alta", "access_code": "GRU-5000"},
            ])
            connection.execute(student_credentials.insert().values(student_id=101, pin_hash=generate_password_hash("0123", method="scrypt")))
            connection.execute(grumpis.insert(), [
                {"id": 42, "n_grumpidex": "001", "nombre": "Prueba", "ps": 50, "clase": "basico", "ataques": [{"nombre": "Ataque", "efecto": "10 daño"}, {"nombre": "Curar", "efecto": "cura 10"}], "tipo": "agua", "img_general": "assets/prueba.png"},
                {"id": 77, "n_grumpidex": "002", "nombre": "Segundo", "ps": 60, "clase": "basico", "ataques": [], "tipo": "agua", "img_general": None},
                {"id": 99, "n_grumpidex": "003", "nombre": "Tercero", "ps": 70, "clase": "basico", "ataques": [], "tipo": "fuego", "img_general": None},
            ])
            connection.execute(student_grumpis.insert().values(student_id=101, grumpi_id=42))

            def override_db():
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_db] = override_db
            with patch.dict(os.environ, {"GAME_AUTH_SECRET": "isolated-integration-test-secret-32-bytes"}):
                client = TestClient(app)
                self.assertEqual(client.post("/auth/check-code", json={"code": " GRU-6445 "}).json()["status"], "require_pin")
                self.assertEqual(client.post("/auth/check-code", json={"code": "gru-6445"}).status_code, 404)
                self.assertEqual(client.post("/auth/check-code", json={"code": "6445"}).status_code, 404)
                self.assertEqual(client.post("/auth/login-pin", json={"code": "GRU-6445", "pin": "9999"}).status_code, 401)
                self.assertIsNone(connection.execute(select(GameProfile.student_id).where(GameProfile.student_id == 101)).first())
                login = client.post("/auth/login-pin", json={"code": " GRU-6445 ", "pin": "0123"})
                self.assertEqual(login.status_code, 200)
                self.assertEqual(login.json()["grumpis"][0]["PS"], 50)
                self.assertEqual(login.json()["grumpis"][0]["ataques"], [{"nombre": "Ataque", "efecto": "10 daño"}, {"nombre": "Curar", "efecto": "cura 10"}])
                self.assertEqual(connection.execute(select(GameProfile.pin_hash).where(GameProfile.student_id == 101)).scalar_one(), connection.execute(select(student_credentials.c.pin_hash).where(student_credentials.c.student_id == 101)).scalar_one())
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                self.assertEqual(client.get("/user/collection/101", headers=headers).json()["unlocked_grumpis"], [42])
                self.assertEqual(client.post("/user/favorite", json={"student_id": 101, "grumpi_id": 42}, headers=headers).status_code, 200)
                source = str(uuid4())
                self.assertEqual(client.patch("/user/update-steps", json={"student_id": 101, "source_id": source, "total_steps": 0}, headers=headers).status_code, 200)
                self.assertEqual(client.patch("/user/update-steps", json={"student_id": 101, "source_id": source, "total_steps": 500}, headers=headers).json()["xp"], 5)
                self.assertEqual(client.patch("/user/update-steps", json={"student_id": 101, "source_id": source, "total_steps": 500}, headers=headers).json()["total_steps"], 500)
                self.assertEqual(client.post("/update-battle-stats/101?result=win", headers=headers).status_code, 410)
                with patch("services.game_service.choose_pack_grumpi", return_value=77):
                    opened = client.post("/user/add-grumpi", json={"student_id": 101}, headers=headers)
                self.assertEqual(opened.status_code, 200)
                self.assertEqual(opened.json()["unlocked_grumpis"], [42, 77])
                self.assertIsNotNone(connection.execute(select(student_grumpis.c.acquired_at).where(student_grumpis.c.grumpi_id == 77)).scalar_one())
                self.assertEqual(client.post("/user/add-grumpi", json={"student_id": 101}, headers=headers).status_code, 429)
                connection.execute(student_grumpis.insert().values(student_id=101, grumpi_id=99))
                started = client.post("/battle/start", json={"student_id": 101, "grumpi_ids": [42, 77, 99]}, headers=headers)
                self.assertEqual(started.status_code, 200)
                self.assertEqual(started.json()["player"][0]["image_url"], "/assets/prueba.png")
                self.assertEqual(len(started.json()["player"][0]["ataques"]), 2)
                battle_id = started.json()["battle_id"]
                switched = client.post(f"/battle/{battle_id}/turn", json={"version": 0, "action": "switch", "target_index": 1}, headers=headers)
                self.assertEqual(switched.status_code, 200)
                self.assertEqual(switched.json()["player_active"], 1)
                self.assertEqual(switched.json()["last_turn"][0]["kind"], "switch")
                self.assertEqual(switched.json()["last_turn"][1]["target"], "player")
                state = connection.execute(select(GameBattle.state).where(GameBattle.id == battle_id)).scalar_one()
                for rival in state["opponent"]:
                    rival["hp"] = 1
                connection.execute(GameBattle.__table__.update().where(GameBattle.id == battle_id).values(state=state))
                for version in range(1, 4):
                    turn = client.post(f"/battle/{battle_id}/turn", json={"version": version, "attack_index": 0}, headers=headers)
                    self.assertEqual(turn.status_code, 200)
                self.assertEqual(turn.json()["status"], "win")
                self.assertEqual(client.post(f"/battle/{battle_id}/turn", json={"version": 4, "attack_index": 0}, headers=headers).status_code, 409)
                self.assertEqual(client.get("/user/collection/101", headers=headers).json()["xp"], 105)
                self.assertEqual(client.post("/auth/check-code", json={"code": "GRU-5000"}).json()["status"], "setup_pin")
                setup = client.post("/auth/setup-pin", json={"code": "GRU-5000", "pin": "0456"})
                self.assertEqual(setup.status_code, 200)
                self.assertEqual(client.post("/auth/login-pin", json={"code": "GRU-5000", "pin": "0456"}).status_code, 200)
        finally:
            if client is not None:
                client.close()
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()
            connection.close()

    def test_real_student_login_with_rolled_back_credential(self):
        connection = engine.connect()
        transaction = connection.begin()
        client = None
        student_id = None
        before_hash = None
        profile_existed = False
        try:
            connection.execute(text("SET LOCAL lock_timeout = '2s'"))
            if not inspect(connection).has_table(GamePinThrottle.__tablename__, schema="public"):
                self.skipTest("game_auth_attempts does not exist")
            student = connection.execute(
                select(students.c.id, students.c.access_code, student_credentials.c.pin_hash)
                .join(student_credentials, student_credentials.c.student_id == students.c.id)
                .where(students.c.access_code.is_not(None), student_credentials.c.pin_hash != "",
                       exists(select(student_grumpis.c.id).where(student_grumpis.c.student_id == students.c.id)))
                .order_by(students.c.id)
                .with_for_update(of=(students, student_credentials), skip_locked=True)
                .limit(1)
            ).first()
            if student is None:
                self.skipTest("No unlocked student with credentials and a collection")
            student_id, code, before_hash = student
            profile_existed = connection.execute(select(GameProfile.student_id).where(GameProfile.student_id == student_id)).first() is not None
            original_ids = connection.execute(
                select(student_grumpis.c.grumpi_id).where(student_grumpis.c.student_id == student_id).order_by(student_grumpis.c.id)
            ).scalars().all()
            connection.execute(
                student_credentials.update().where(student_credentials.c.student_id == student_id)
                .values(pin_hash=generate_password_hash("0123", method="scrypt"))
            )
            connection.execute(GamePinThrottle.__table__.delete().where(GamePinThrottle.student_id == student_id))

            def override_db():
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_db] = override_db
            with patch.dict(os.environ, {"GAME_AUTH_SECRET": "isolated-integration-test-secret-32-bytes"}):
                client = TestClient(app)
                response = client.post("/auth/login-pin", json={"code": code, "pin": "0123"})
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result["student_id"], student_id)
                self.assertEqual(result["unlocked_grumpis"], original_ids)
                self.assertEqual([card["id"] for card in result["grumpis"]], original_ids)
                self.assertNotIn("pin_hash", result)
        finally:
            if client is not None:
                client.close()
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()
            connection.close()

        with engine.connect() as verify:
            self.assertTrue(verify.execute(select(student_credentials.c.pin_hash).where(student_credentials.c.student_id == student_id)).scalar_one() == before_hash)
            self.assertEqual(verify.execute(select(GameProfile.student_id).where(GameProfile.student_id == student_id)).first() is not None, profile_existed)

    def test_real_student_cycle_rolls_back(self):
        self.assertEqual(engine.dialect.name, "postgresql", "The integration test requires PostgreSQL")
        connection = engine.connect()
        transaction = connection.begin()
        client = None
        student_id = None
        completed = False
        try:
            connection.execute(text("SET LOCAL lock_timeout = '2s'"))
            other_students = aliased(students)
            unique_code = (
                select(func.count()).select_from(other_students)
                .where(other_students.c.access_code == students.c.access_code)
                .correlate(students).scalar_subquery() == 1
            )
            has_collection = exists(select(student_grumpis.c.id).where(student_grumpis.c.student_id == students.c.id))
            has_profile = exists(select(GameProfile.student_id).where(GameProfile.student_id == students.c.id))
            has_credentials = exists(select(student_credentials.c.id).where(student_credentials.c.student_id == students.c.id))
            student = connection.execute(
                select(students.c.id, students.c.access_code)
                .where(students.c.access_code.is_not(None), func.length(students.c.access_code).between(1, 12),
                       unique_code, has_collection, ~has_profile, ~has_credentials)
                .order_by(students.c.id)
                .with_for_update(of=students, skip_locked=True)
                .limit(1)
            ).first()
            if student is None:
                self.skipTest("No unlocked student without credentials or game profile and with a unique code and collection")
            if not inspect(connection).has_table(GamePinThrottle.__tablename__, schema="public"):
                self.skipTest("The game_auth_attempts table must be created by backend startup before this test")
            if not all(inspect(connection).has_table(table.__tablename__, schema="public") for table in (GameStepSource, GameStepBudget)):
                self.skipTest("The step tables must be created by backend startup before this test")
            student_id, code = student
            invalid_code = "QA-MISSING"
            while connection.execute(select(exists().where(students.c.access_code == invalid_code))).scalar_one():
                invalid_code = os.urandom(6).hex()

            def override_db():
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    yield session

            app.dependency_overrides[get_db] = override_db
            with patch.dict(os.environ, {"GAME_AUTH_SECRET": "isolated-integration-test-secret-32-bytes"}):
                client = TestClient(app)
                check = client.post("/auth/check-code", json={"code": code})
                self.assertEqual(check.status_code, 200)
                self.assertEqual(check.json()["status"], "setup_pin")
                self.assertEqual(client.post("/auth/check-code", json={"code": invalid_code}).status_code, 404)
                setup = client.post("/auth/setup-pin", json={"code": code, "pin": "0123"})
                self.assertEqual(setup.status_code, 200)
                self.assertEqual(setup.json()["student_id"], student_id)
                self.assertEqual(client.post("/auth/setup-pin", json={"code": code, "pin": "0123"}).status_code, 409)
                self.assertEqual(client.post("/auth/login-pin", json={"code": code, "pin": "9999"}).status_code, 401)
                login = client.post("/auth/login-pin", json={"code": code, "pin": "0123"})
                self.assertEqual(login.status_code, 200)
                self.assertEqual(client.post("/auth/check-code", json={"code": code}).json()["status"], "require_pin")
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
                collection = client.get(f"/user/collection/{student_id}", headers=headers)
                self.assertEqual(collection.status_code, 200)
                profile = collection.json()
                self.assertTrue(profile["unlocked_grumpis"])
                favorite = profile["unlocked_grumpis"][0]
                response = client.post("/user/favorite", json={"student_id": student_id, "grumpi_id": favorite}, headers=headers)
                self.assertEqual(response.status_code, 200)
                source = str(uuid4())
                self.assertEqual(client.patch("/user/update-steps", json={"student_id": student_id, "source_id": source, "total_steps": 0}, headers=headers).status_code, 200)
                steps = client.patch("/user/update-steps", json={"student_id": student_id, "source_id": source, "total_steps": 500}, headers=headers)
                self.assertEqual(steps.status_code, 200)
                self.assertEqual(steps.json()["total_steps"], profile["total_steps"] + 500)
                self.assertEqual(steps.json()["xp"], profile["xp"] + 5)
                battle = client.post(f"/update-battle-stats/{student_id}?result=win", headers=headers)
                self.assertEqual(battle.status_code, 410)
                final = client.get(f"/user/collection/{student_id}", headers=headers)
                self.assertEqual(final.status_code, 200)
                self.assertEqual(final.json()["favorite_grumpi_id"], favorite)
                self.assertEqual(final.json()["battles_won"], profile["battles_won"])
                self.assertEqual(final.json()["xp"], profile["xp"] + 5)
                completed = True
        finally:
            if client is not None:
                client.close()
            app.dependency_overrides.pop(get_db, None)
            transaction.rollback()
            connection.close()

        if completed:
            with engine.connect() as verify:
                self.assertIsNone(verify.execute(select(GameProfile.student_id).where(GameProfile.student_id == student_id)).first())
                self.assertIsNone(verify.execute(select(GamePinThrottle.student_id).where(GamePinThrottle.student_id == student_id)).first())


if __name__ == "__main__":
    unittest.main()
