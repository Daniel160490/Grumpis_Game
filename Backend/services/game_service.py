from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import case, func, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models.game_profile import GameProfile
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


def update_steps(db: Session, student_id: int, steps: int) -> dict:
    xp_gain = steps // 100
    result = db.execute(
        update(GameProfile)
        .where(
            GameProfile.student_id == student_id,
            GameProfile.total_steps <= 2147483647 - steps,
            GameProfile.xp <= 2147483647 - xp_gain,
        )
        .values(total_steps=GameProfile.total_steps + steps, xp=GameProfile.xp + xp_gain)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="El total de pasos o XP excede el límite")
    db.commit()
    profile = db.get(GameProfile, student_id)
    return {"status": "updated", "total_steps": profile.total_steps, "xp": profile.xp}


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
