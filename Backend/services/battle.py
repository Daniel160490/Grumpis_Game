import copy
import json
import re
import uuid

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from models.battle import GameBattle
from models.shared import grumpis, student_grumpis
from services.game_service import apply_battle_reward


ADVANTAGE = {
    "fuego": "vida", "vida": "tierra", "tierra": "rayo",
    "rayo": "agua", "agua": "fuego", "luz": "oscuridad", "oscuridad": "luz",
}


def parse_attacks(raw, grumpi_type: str) -> list:
    if isinstance(raw, str):
        if not raw.strip():
            raw = []
        else:
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=503, detail="Datos de ataques de Grumpi inválidos") from exc
    if raw is None or raw == []:
        return [{"nombre": "Ataque básico", "tipo": grumpi_type, "damage": 10}]
    if not isinstance(raw, list):
        raise HTTPException(status_code=503, detail="Datos de ataques de Grumpi inválidos")
    attacks = []
    for attack in raw:
        if not isinstance(attack, dict) or not isinstance(attack.get("nombre"), str) or not attack["nombre"].strip():
            raise HTTPException(status_code=503, detail="Datos de ataques de Grumpi inválidos")
        effect = attack.get("efecto")
        if not isinstance(effect, str):
            raise HTTPException(status_code=503, detail="Ataque sin daño compatible con el combate")
        match = re.fullmatch(r"\s*(\d+)(?:\s+daño)?\s*", effect, flags=re.IGNORECASE)
        if not match or int(match.group(1)) <= 0:
            raise HTTPException(status_code=503, detail="Efecto de ataque no compatible con el combate")
        attack_type = attack.get("tipo") or grumpi_type
        if not isinstance(attack_type, str):
            raise HTTPException(status_code=503, detail="Tipo de ataque inválido")
        attacks.append({"nombre": attack["nombre"], "tipo": attack_type, "damage": int(match.group(1))})
    return attacks


def fighter(row) -> dict:
    if row["ps"] <= 0:
        raise HTTPException(status_code=503, detail="PS de Grumpi inválidos")
    return {
        "id": row["id"], "nombre": row["nombre"], "tipo": row["tipo"],
        "clase": row["clase"], "img_general": row["img_general"],
        "ps": row["ps"], "hp": row["ps"],
        "ataques": parse_attacks(row["ataques"], row["tipo"]),
    }


def response(battle: GameBattle) -> dict:
    return {"battle_id": battle.id, "version": battle.version, "status": battle.status, **battle.state}


def start(db: Session, student_id: int, ids: list[int]) -> dict:
    owned = db.execute(
        select(grumpis)
        .join(student_grumpis, student_grumpis.c.grumpi_id == grumpis.c.id)
        .where(student_grumpis.c.student_id == student_id)
    ).mappings().all()
    if len(owned) < 3:
        raise HTTPException(status_code=400, detail="Necesitas al menos 3 Grumpis en tu colección para poder combatir")
    by_id = {row["id"]: row for row in owned}
    if len(set(ids)) != 3 or not all(item in by_id for item in ids):
        raise HTTPException(status_code=400, detail="Selecciona tres Grumpis distintos de tu colección")
    opponents = db.execute(select(grumpis).order_by(func.random()).limit(3)).mappings().all()
    if len(opponents) < 3:
        raise HTTPException(status_code=503, detail="No hay suficientes Grumpis rivales")
    state = {
        "player": [fighter(by_id[item]) for item in ids],
        "opponent": [fighter(row) for row in opponents],
        "player_active": 0, "opponent_active": 0, "last_turn": [],
    }
    battle = GameBattle(id=str(uuid.uuid4()), student_id=student_id, version=0, status="active", state=state)
    db.add(battle)
    db.commit()
    return response(battle)


def get(db: Session, student_id: int, battle_id: str) -> dict:
    battle = db.execute(select(GameBattle).where(GameBattle.id == battle_id, GameBattle.student_id == student_id)).scalar_one_or_none()
    if battle is None:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    return response(battle)


def damage(attack: dict, defender: dict) -> int:
    attacking = attack["tipo"].strip().lower()
    defending = defender["tipo"].strip().lower()
    # Luz y Oscuridad son mutuamente fuertes, no simultáneamente débiles.
    if ADVANTAGE.get(attacking) == defending:
        return max(1, attack["damage"] * 3 // 2)
    if ADVANTAGE.get(defending) == attacking:
        return max(1, attack["damage"] // 2)
    return attack["damage"]


def strike(state: dict, attacker_side: str, target_side: str, attack_index: int) -> None:
    attacker = state[attacker_side][state[attacker_side + "_active"]]
    target = state[target_side][state[target_side + "_active"]]
    attack = attacker["ataques"][attack_index]
    dealt = min(target["hp"], damage(attack, target))
    target["hp"] -= dealt
    state["last_turn"].append({"side": attacker_side, "attack": attack["nombre"], "damage": dealt})
    if target["hp"] == 0:
        state[target_side + "_active"] += 1


def turn(db: Session, student_id: int, battle_id: str, version: int, attack_index: int) -> dict:
    battle = db.execute(select(GameBattle).where(GameBattle.id == battle_id, GameBattle.student_id == student_id)).scalar_one_or_none()
    if battle is None:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    if battle.status != "active" or battle.version != version:
        raise HTTPException(status_code=409, detail="El combate ha cambiado o ya ha terminado")
    state = copy.deepcopy(battle.state)
    player = state["player"][state["player_active"]]
    if attack_index >= len(player["ataques"]):
        raise HTTPException(status_code=400, detail="Ataque no disponible")
    state["last_turn"] = []
    strike(state, "player", "opponent", attack_index)
    status = "active"
    if state["opponent_active"] == len(state["opponent"]):
        status = "win"
    else:
        strike(state, "opponent", "player", 0)
        if state["player_active"] == len(state["player"]):
            status = "loss"
    changed = db.execute(
        update(GameBattle)
        .where(GameBattle.id == battle_id, GameBattle.student_id == student_id,
               GameBattle.version == version, GameBattle.status == "active")
        .values(state=state, status=status, version=version + 1)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="El combate ha cambiado o ya ha terminado")
    if status != "active":
        apply_battle_reward(db, student_id, status)
    db.commit()
    db.refresh(battle)
    return response(battle)
