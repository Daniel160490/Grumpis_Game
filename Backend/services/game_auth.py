import hashlib
import hmac
import logging
import os
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import delete, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db
from models.game_profile import GamePinThrottle, GameProfile
from models.shared import student_credentials, students


TOKEN_MAX_AGE = 8 * 60 * 60
MAX_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(minutes=15)
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def get_secret() -> str:
    secret = os.environ.get("GAME_AUTH_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Autenticación del juego no configurada")
    return secret


def serializer():
    return URLSafeTimedSerializer(
        get_secret(), salt="grumpis-game-session",
        signer_kwargs={"digest_method": hashlib.sha256},
    )


def pin_fingerprint(pin_hash: str) -> str:
    return hmac.new(get_secret().encode("utf-8"), pin_hash.encode("utf-8"), hashlib.sha256).hexdigest()


def issue_token(student_id: int, pin_hash: str) -> str:
    return serializer().dumps({"student_id": student_id, "pin_version": pin_fingerprint(pin_hash)})


def get_pin_hash(db: Session, student_id: int) -> str | None:
    return db.execute(
        select(student_credentials.c.pin_hash).where(student_credentials.c.student_id == student_id)
    ).scalar_one_or_none()


def current_student_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> int:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Se requiere una sesión válida")
    try:
        payload = serializer().loads(credentials.credentials, max_age=TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        raise HTTPException(status_code=401, detail="Sesión inválida o caducada")
    if not isinstance(payload, dict) or type(payload.get("student_id")) is not int or not isinstance(payload.get("pin_version"), str):
        raise HTTPException(status_code=401, detail="Sesión inválida o caducada")
    student_id = payload["student_id"]
    pin_hash = get_pin_hash(db, student_id)
    if not pin_hash or db.get(GameProfile, student_id) is None:
        raise HTTPException(status_code=401, detail="Sesión inválida o caducada")
    if not hmac.compare_digest(payload["pin_version"], pin_fingerprint(pin_hash)):
        raise HTTPException(status_code=401, detail="Sesión inválida o caducada")
    return student_id


def require_owner(student_id: int, authenticated_id: int) -> None:
    if student_id != authenticated_id:
        raise HTTPException(status_code=403, detail="No puedes acceder al perfil de otro alumno")


def find_student(db: Session, code: str):
    code = code.strip()
    if not code:
        return None
    matches = db.execute(
        select(students.c.id, students.c.nombre).where(students.c.access_code == code).limit(2)
    ).all()
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail="El código coincide con varios alumnos; contacta con tu profesor")
    return matches[0] if matches else None


def check_code(db: Session, code: str) -> dict:
    student = find_student(db, code)
    if student is None:
        raise HTTPException(status_code=404, detail="Código de alumno no encontrado")
    return {"name": student.nombre, "status": "require_pin" if get_pin_hash(db, student.id) else "setup_pin"}


def ensure_profile(db: Session, student_id: int, pin_hash: str) -> None:
    if db.get(GameProfile, student_id) is not None:
        return
    try:
        with db.begin_nested():
            db.execute(insert(GameProfile).values(student_id=student_id, pin_hash=pin_hash or ""))
    except IntegrityError:
        if db.get(GameProfile, student_id) is None:
            raise


def setup_pin(db: Session, code: str, pin: str):
    serializer()
    student = find_student(db, code)
    if student is None:
        raise HTTPException(status_code=404, detail="Código de alumno no encontrado")
    if get_pin_hash(db, student.id):
        raise HTTPException(status_code=409, detail="El PIN ya está configurado")
    pin_hash = generate_password_hash(pin, method="scrypt")
    try:
        existing = db.execute(select(student_credentials.c.id).where(student_credentials.c.student_id == student.id)).first()
        if existing is None:
            db.execute(insert(student_credentials).values(student_id=student.id, pin_hash=pin_hash))
        else:
            result = db.execute(
                update(student_credentials)
                .where(student_credentials.c.student_id == student.id,
                       or_(student_credentials.c.pin_hash.is_(None), student_credentials.c.pin_hash == ""))
                .values(pin_hash=pin_hash, pin_encrypted=None)
            )
            if result.rowcount != 1:
                raise HTTPException(status_code=409, detail="El PIN ya está configurado")
        ensure_profile(db, student.id, pin_hash)
        db.commit()
    except IntegrityError:
        db.rollback()
        if get_pin_hash(db, student.id):
            raise HTTPException(status_code=409, detail="El PIN ya está configurado")
        raise
    return student, pin_hash


def reserve_attempt(db: Session, student_id: int) -> None:
    now = datetime.now(timezone.utc)
    for _ in range(2):
        db.execute(
            update(GamePinThrottle)
            .where(GamePinThrottle.student_id == student_id, GamePinThrottle.window_started_at <= now - ATTEMPT_WINDOW)
            .values(attempts=0, window_started_at=now)
        )
        result = db.execute(
            update(GamePinThrottle)
            .where(GamePinThrottle.student_id == student_id, GamePinThrottle.attempts < MAX_ATTEMPTS)
            .values(attempts=GamePinThrottle.attempts + 1)
        )
        if result.rowcount == 1:
            db.commit()
            return
        if db.get(GamePinThrottle, student_id) is not None:
            db.rollback()
            raise HTTPException(status_code=429, detail="Demasiados intentos. Espera 15 minutos.", headers={"Retry-After": "900"})
        db.add(GamePinThrottle(student_id=student_id, attempts=1, window_started_at=now))
        try:
            db.commit()
            return
        except IntegrityError:
            db.rollback()
    raise HTTPException(status_code=503, detail="No se pudo verificar el límite de intentos")


def verify_pin(pin_hash: str, pin: str) -> bool:
    try:
        if pin_hash.startswith(("$2a$", "$2b$", "$2y$")):
            return bcrypt.checkpw(pin.encode("ascii"), pin_hash.encode("ascii"))
        return check_password_hash(pin_hash, pin)
    except (ValueError, UnicodeError) as exc:
        logger.error("Formato de hash de PIN no válido (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="No se pudo verificar el PIN; contacta con tu profesor") from exc


def login_pin(db: Session, code: str, pin: str):
    serializer()
    student = find_student(db, code)
    if student is None:
        raise HTTPException(status_code=401, detail="Código o PIN incorrectos")
    if not get_pin_hash(db, student.id):
        raise HTTPException(status_code=401, detail="Código o PIN incorrectos")
    reserve_attempt(db, student.id)
    pin_hash = db.execute(
        select(student_credentials.c.pin_hash)
        .where(student_credentials.c.student_id == student.id)
        .with_for_update()
    ).scalar_one_or_none()
    if not pin_hash or not verify_pin(pin_hash, pin):
        raise HTTPException(status_code=401, detail="Código o PIN incorrectos")
    ensure_profile(db, student.id, pin_hash)
    db.execute(delete(GamePinThrottle).where(GamePinThrottle.student_id == student.id))
    db.commit()
    return student, pin_hash
