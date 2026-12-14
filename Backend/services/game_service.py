from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import case, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.game_profile import GameProfile, GameStepBudget, GameStepSource
from models.shared import grumpis, student_grumpis, students


def get_profile(db: Session, student_id: int) -> dict:
    row = db.execute(
        select(GameProfile, students.c.nombre)
        .join(students, students.c.id == GameProfile.student_id)
        .where(GameProfile.student_id == student_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Perfil de juego no encontrado")
    profile, name = row
    collection = db.execute(
        select(grumpis, student_grumpis.c.acquired_at)
        .join(student_grumpis, student_grumpis.c.grumpi_id == grumpis.c.id)
        .where(student_grumpis.c.student_id == student_id)
        .order_by(student_grumpis.c.id)
    ).mappings().all()
    return {
        "student_id": profile.student_id,
        "name": name,
        "total_steps": profile.total_steps,
        "xp": profile.xp,
        "level": profile.level,
        "battles_won": profile.battles_won,
        "battles_lost": profile.battles_lost,
        "favorite_grumpi_id": profile.favorite_grumpi_id,
        "last_pack_opened_at": profile.last_pack_opened_at,
        "unlocked_grumpis": [item["id"] for item in collection],
        "grumpis": [{**item, "PS": item["ps"]} for item in collection],
    }


def set_favorite(db: Session, student_id: int, grumpi_id: int) -> None:
    owned = db.execute(
        select(student_grumpis.c.id).where(
            student_grumpis.c.student_id == student_id,
            student_grumpis.c.grumpi_id == grumpi_id,
        )
    ).first()
    if owned is None:
        raise HTTPException(status_code=400, detail="El alumno no tiene ese Grumpi")
    db.execute(update(GameProfile).where(GameProfile.student_id == student_id).values(favorite_grumpi_id=grumpi_id))
    db.commit()


def choose_pack_grumpi(db: Session) -> int:
    game_codes = [f"{number:03d}" for number in range(1, 161)]
    grumpi_id = db.execute(
        select(grumpis.c.id)
        .where(grumpis.c.n_grumpidex.in_(game_codes))
        .order_by(func.random())
        .limit(1)
    ).scalar_one_or_none()
    if grumpi_id is None:
        raise HTTPException(status_code=503, detail="No hay Grumpis disponibles para abrir sobres")
    return grumpi_id


def open_pack(db: Session, student_id: int) -> dict:
    now = datetime.now(timezone.utc)
    result = db.execute(
        update(GameProfile)
        .where(
            GameProfile.student_id == student_id,
            or_(GameProfile.last_pack_opened_at.is_(None), GameProfile.last_pack_opened_at <= now - timedelta(hours=24)),
        )
        .values(last_pack_opened_at=now)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=429, detail="Debes esperar 24h para abrir otro sobre")
    try:
        grumpi_id = choose_pack_grumpi(db)
    except HTTPException:
        db.rollback()
        raise
    owned = db.execute(
        select(student_grumpis.c.id).where(
            student_grumpis.c.student_id == student_id,
            student_grumpis.c.grumpi_id == grumpi_id,
        )
    ).first()
    try:
        if owned is None:
            db.execute(insert(student_grumpis).values(
                student_id=student_id, grumpi_id=grumpi_id,
                acquired_at=now.replace(tzinfo=None),
            ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="La colección cambió durante la apertura; inténtalo de nuevo")
    return {**get_profile(db, student_id), "opened_grumpi_id": grumpi_id}


def update_steps(db: Session, student_id: int, source_id: str, total: int) -> dict:
    # This write serializes all sources belonging to one profile, including on SQLite.
    locked = db.execute(update(GameProfile).where(GameProfile.student_id == student_id).values(total_steps=GameProfile.total_steps))
    if locked.rowcount != 1:
        raise HTTPException(status_code=404, detail="Perfil de juego no encontrado")
    profile = db.get(GameProfile, student_id)
    source = db.get(GameStepSource, source_id)
    now = datetime.now(timezone.utc)
    if source is None:
        if total != 0:
            raise HTTPException(status_code=409, detail="El contador debe registrarse antes de empezar")
        source = GameStepSource(source_id=source_id, student_id=student_id, total=0)
        db.add(source)
    elif source.student_id != student_id:
        raise HTTPException(status_code=403, detail="El contador pertenece a otro alumno")
    if total < source.total:
        raise HTTPException(status_code=409, detail="El contador de pasos ha retrocedido")
    delta = total - source.total
    budget = db.get(GameStepBudget, student_id)
    if budget is None:
        budget = GameStepBudget(student_id=student_id, available=500 * 60, updated_at=now)
        db.add(budget)
    updated = budget.updated_at
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    elapsed = max(0, int((now - updated).total_seconds()))
    credit = budget.available + elapsed * 250
    if delta * 60 > credit:
        raise HTTPException(status_code=429, detail="Los pasos superan el límite permitido; inténtalo más tarde")
    if profile.total_steps > 2147483647 - delta:
        raise HTTPException(status_code=400, detail="El total de pasos excede el límite")
    xp_gain = (profile.total_steps + delta) // 100 - profile.total_steps // 100
    if profile.xp > 2147483647 - xp_gain:
        raise HTTPException(status_code=400, detail="La XP excede el límite")
    profile.total_steps += delta
    profile.xp += xp_gain
    while profile.xp >= profile.level * 1000:
        profile.xp -= profile.level * 1000
        profile.level += 1
    source.total = total
    if delta:
        budget.available = min(2147483647, credit - delta * 60)
        budget.updated_at = updated + timedelta(seconds=elapsed)
    last_opened = profile.last_pack_opened_at
    if last_opened is not None and last_opened.tzinfo is None:
        last_opened = last_opened.replace(tzinfo=timezone.utc)
    available_at = last_opened + timedelta(hours=24) if last_opened else None
    result = {
        "status": "updated", "total_steps": profile.total_steps, "xp": profile.xp, "level": profile.level,
        "accepted_total": source.total, "pack_available_at": available_at,
        "pack_ready": available_at is None or available_at <= now,
        "pack_wait_seconds": max(0, int((available_at - now).total_seconds())) if available_at else 0,
        "xp_to_next_level": max(0, profile.level * 1000 - profile.xp),
    }
    db.commit()
    return result


def apply_battle_reward(db: Session, student_id: int, result: str) -> None:
    xp_gain = 100 if result == "win" else 20
    next_xp = GameProfile.xp + xp_gain
    target = GameProfile.level * 1000
    values = {
        "xp": case((next_xp >= target, next_xp - target), else_=next_xp),
        "level": case((next_xp >= target, GameProfile.level + 1), else_=GameProfile.level),
    }
    if result == "win":
        values["battles_won"] = GameProfile.battles_won + 1
    else:
        values["battles_lost"] = GameProfile.battles_lost + 1
    db.execute(update(GameProfile).where(GameProfile.student_id == student_id).values(**values))
