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


def parse_effects(text: str) -> list[dict]:
    prefix = re.match(r"^\s*\d+(?:\s+daño)?(?:\s*[:+\-]\s*|\s+y\s+|\s*$)", text, re.IGNORECASE)
    if prefix:
        text = text[prefix.end():]
    if not text.strip():
        return []
    effects = []
    for part in re.split(r"\s*(?:\+|;|\by\b)\s*", text.strip(" ."), flags=re.IGNORECASE):
        part = part.strip(" .")
        healing = re.fullmatch(r"(?:se\s+)?(?:cura|curación|curacion|recupera)\s+(\d+)\s*(?:ps|puntos de salud)?", part, re.IGNORECASE)
        drain = re.fullmatch(r"(?:robo de vida|roba)\s+(\d+)(%)?(?:\s*(?:del?\s+daño|ps))?", part, re.IGNORECASE)
        bonus = re.fullmatch(r"bonificaci[oó]n elemental\s*[x×]\s*(\d+(?:[.,]\d+)?)", part, re.IGNORECASE)
        if healing and int(healing.group(1)) > 0:
            effects.append({"kind": "heal", "amount": int(healing.group(1))})
        elif drain and int(drain.group(1)) > 0 and (not drain.group(2) or int(drain.group(1)) <= 100):
            effects.append({"kind": "drain", "amount": int(drain.group(1)), "percent": bool(drain.group(2))})
        elif re.fullmatch(r"robo de vida", part, re.IGNORECASE):
            effects.append({"kind": "drain", "amount": 50, "percent": True})
        elif re.fullmatch(r"(?:quema|quemadura)(?:\s+(?:al\s+)?(?:objetivo|enemigo))?", part, re.IGNORECASE):
            effects.append({"kind": "burn"})
        elif re.fullmatch(r"(?:paraliza|parálisis|paralisis)(?:\s+(?:al\s+)?(?:objetivo|enemigo))?", part, re.IGNORECASE):
            effects.append({"kind": "paralyze"})
        elif bonus:
            multiplier = float(bonus.group(1).replace(",", "."))
            if not 0 < multiplier <= 10:
                raise HTTPException(status_code=503, detail="Bonificación elemental inválida")
            effects.append({"kind": "bonus", "multiplier": multiplier})
        else:
            raise HTTPException(status_code=503, detail="Efecto de ataque no compatible con el combate")
    return effects


def parse_attacks(raw, grumpi_type: str, ps: int) -> list:
    if isinstance(raw, str):
        if not raw.strip():
            raw = []
        else:
            try:
                raw = json.loads(raw)
            except json.JSONDecodeError:
                lines = [line.strip() for line in raw.splitlines() if line.strip()]
                parts = [line.split("|") for line in lines]
                if not all(len(part) == 4 for part in parts):
                    raise HTTPException(status_code=503, detail="Datos de ataques de Grumpi inválidos")
                raw = [{"nombre": p[0].strip(), "dano": p[1].strip(), "tipo": p[2].strip(), "efecto": p[3].strip()} for p in parts]
    if raw is None or raw == []:
        return [
            {"nombre": f"Golpe de {grumpi_type}", "tipo": grumpi_type, "damage": max(1, ps // 10), "dano": max(1, ps // 10), "efecto": ""},
            {"nombre": f"Impacto de {grumpi_type}", "tipo": grumpi_type, "damage": max(1, ps // 5), "dano": max(1, ps // 5), "efecto": ""},
        ]
    if not isinstance(raw, list) or len(raw) != 2:
        raise HTTPException(status_code=503, detail="Se necesitan dos ataques reales para el Grumpi")
    attacks = []
    for attack in raw:
        if not isinstance(attack, dict) or not isinstance(attack.get("nombre"), str) or not attack["nombre"].strip():
            raise HTTPException(status_code=503, detail="Datos de ataques de Grumpi inválidos")
        effect = attack.get("efecto") or ""
        if not isinstance(effect, str):
            raise HTTPException(status_code=503, detail="Efecto de ataque inválido")
        base = attack.get("dano", attack.get("daño", attack.get("damage")))
        if base is None:
            match = re.match(r"^\s*(\d+)(?:\s+daño)?(?:\s*[:+\-]\s*|\s+y\s+|\s*$)", effect, re.IGNORECASE)
            if match:
                base = match.group(1)
            else:
                base = 0
        if isinstance(base, bool) or not re.fullmatch(r"\d+", str(base)) or int(base) > 100000:
            raise HTTPException(status_code=503, detail="Daño de ataque inválido")
        parsed_effects = parse_effects(effect)
        if int(base) == 0 and not parsed_effects:
            raise HTTPException(status_code=503, detail="Ataque sin daño ni efecto")
        attack_type = attack.get("tipo") or grumpi_type
        if not isinstance(attack_type, str):
            raise HTTPException(status_code=503, detail="Tipo de ataque inválido")
        attacks.append({"nombre": attack["nombre"], "tipo": attack_type, "damage": int(base), "dano": int(base), "efecto": effect.strip()})
    return attacks


def image_url(value):
    if value and not re.match(r"^https?://", value, re.IGNORECASE):
        return "/" + value.lstrip("/")
    return value


def upgrade_state(state: dict) -> dict:
    state = copy.deepcopy(state)
    for card in state["player"] + state["opponent"]:
        card["img_general"] = image_url(card["img_general"])
        card["image_url"] = card["img_general"]
        for attack in card["ataques"]:
            attack.setdefault("dano", attack["damage"])
            attack.setdefault("efecto", "")
    return state


def fighter(row) -> dict:
    if row["ps"] <= 0:
        raise HTTPException(status_code=503, detail="PS de Grumpi inválidos")
    return {
        "id": row["id"], "nombre": row["nombre"], "tipo": row["tipo"],
        "clase": row["clase"], "img_general": image_url(row["img_general"]),
        "image_url": image_url(row["img_general"]),
        "ps": row["ps"], "hp": row["ps"],
        "ataques": parse_attacks(row["ataques"], row["tipo"], row["ps"]),
    }


def response(battle: GameBattle) -> dict:
    state = upgrade_state(battle.state)
    active = state["player_active"]
    requires_switch = battle.status == "active" and (
        active >= len(state["player"]) or state["player"][active]["hp"] <= 0
    )
    return {"battle_id": battle.id, "version": battle.version, "status": battle.status, **state, "requires_switch": requires_switch}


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


def effectiveness(attack: dict, defender: dict) -> str:
    attacking = attack["tipo"].strip().lower()
    defending = defender["tipo"].strip().lower()
    if ADVANTAGE.get(attacking) == defending:
        return "super_effective"
    if ADVANTAGE.get(defending) == attacking:
        return "not_very_effective"
    return "neutral"


def damage(attack: dict, defender: dict) -> int:
    if attack["damage"] == 0:
        return 0
    bonus = 1.0
    for effect in parse_effects(attack.get("efecto", "")):
        if effect["kind"] == "bonus":
            bonus *= effect["multiplier"]
    matchup = effectiveness(attack, defender)
    if matchup == "super_effective":
        bonus *= 1.5
    elif matchup == "not_very_effective":
        bonus *= 0.5
    return max(1, int(attack["damage"] * bonus))


def strike(state: dict, attacker_side: str, target_side: str, attack_index: int) -> None:
    attacker = state[attacker_side][state[attacker_side + "_active"]]
    target = state[target_side][state[target_side + "_active"]]
    statuses = attacker.setdefault("effects", {})
    if statuses.get("burn_turns", 0):
        dealt = min(attacker["hp"], 15)
        attacker["hp"] -= dealt
        statuses["burn_turns"] -= 1
        state["last_turn"].append({"side": attacker_side, "target": attacker_side, "actor_index": state[attacker_side + "_active"], "target_index": state[attacker_side + "_active"], "kind": "burn", "attack": "Quemadura", "damage": dealt, "detail": f"Quemadura: pierde {dealt} PS."})
        if attacker["hp"] == 0:
            advance_opponent(state, attacker_side)
            return
    if statuses.pop("paralyzed", False):
        state["last_turn"].append({"side": attacker_side, "target": attacker_side, "actor_index": state[attacker_side + "_active"], "target_index": state[attacker_side + "_active"], "kind": "paralysis", "attack": "Parálisis", "damage": 0, "detail": "Pierde el turno por parálisis."})
        return
    attack = attacker["ataques"][attack_index]
    dealt = min(target["hp"], damage(attack, target))
    target["hp"] -= dealt
    details = []
    for effect in parse_effects(attack.get("efecto", "")):
        kind = effect["kind"]
        if kind in ("heal", "drain"):
            amount = effect["amount"]
            if kind == "drain" and effect["percent"]:
                amount = dealt * amount // 100
            recovered = min(amount, attacker["ps"] - attacker["hp"])
            attacker["hp"] += recovered
            details.append(f"{'Robo de vida' if kind == 'drain' else 'Curación'}: recupera {recovered} PS.")
        elif kind == "burn" and target["hp"] > 0:
            target.setdefault("effects", {})["burn_turns"] = 3
            details.append("El objetivo sufre quemadura durante 3 turnos.")
        elif kind == "paralyze" and target["hp"] > 0:
            target.setdefault("effects", {})["paralyzed"] = True
            details.append("El objetivo pierde su siguiente turno por parálisis.")
        elif kind == "bonus":
            details.append(f"Bonificación elemental ×{effect['multiplier']:g}.")
    state["last_turn"].append({
        "side": attacker_side, "target": target_side, "kind": "attack", "attack": attack["nombre"],
        "actor_index": state[attacker_side + "_active"], "target_index": state[target_side + "_active"],
        "damage": dealt, "detail": " ".join(details),
        "effectiveness": effectiveness(attack, target) if attack["damage"] > 0 else "neutral",
        "critical": False,
    })
    if target["hp"] == 0:
        advance_opponent(state, target_side)


def advance_opponent(state: dict, side: str) -> None:
    if side == "opponent":
        state["opponent_active"] = next((index for index, card in enumerate(state["opponent"]) if card["hp"] > 0), len(state["opponent"]))


def turn(db: Session, student_id: int, battle_id: str, version: int, action: str, attack_index: int | None, target_index: int | None) -> dict:
    battle = db.execute(select(GameBattle).where(GameBattle.id == battle_id, GameBattle.student_id == student_id)).scalar_one_or_none()
    if battle is None:
        raise HTTPException(status_code=404, detail="Combate no encontrado")
    if battle.status != "active" or battle.version != version:
        raise HTTPException(status_code=409, detail="El combate ha cambiado o ya ha terminado")
    state = upgrade_state(battle.state)
    current_index = state["player_active"]
    player = state["player"][current_index] if current_index < len(state["player"]) else None
    requires_switch = player is None or player["hp"] <= 0
    state["last_turn"] = []
    if action == "switch":
        if target_index is None or target_index >= len(state["player"]) or state["player"][target_index]["hp"] <= 0 or target_index == current_index:
            raise HTTPException(status_code=400, detail="Selecciona otro Grumpi que tenga PS")
        state["player_active"] = target_index
        state["last_turn"].append({"side": "player", "kind": "switch", "target": None, "actor_index": target_index, "attack": "Cambio", "damage": 0, "detail": f"Entra {state['player'][target_index]['nombre']}."})
        enemy_turn = not requires_switch
    else:
        if requires_switch:
            raise HTTPException(status_code=409, detail="Debes elegir un Grumpi con PS para continuar")
        if attack_index is None or attack_index >= len(player["ataques"]):
            raise HTTPException(status_code=400, detail="Ataque no disponible")
        strike(state, "player", "opponent", attack_index)
        enemy_turn = player["hp"] > 0
    status = "active"
    if not any(card["hp"] > 0 for card in state["opponent"]):
        status = "win"
    elif not any(card["hp"] > 0 for card in state["player"]):
        status = "loss"
    elif enemy_turn:
        strike(state, "opponent", "player", 0)
        if not any(card["hp"] > 0 for card in state["opponent"]):
            status = "win"
        elif not any(card["hp"] > 0 for card in state["player"]):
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
