from pydantic import BaseModel, Field, JsonValue, StrictInt, model_validator
from typing import List, Optional
from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import ConfigDict


class CodeRequest(BaseModel):
    code: str = Field(strict=True, min_length=1, max_length=128)


class PinRequest(CodeRequest):
    pin: str = Field(strict=True, min_length=4, max_length=4, pattern=r"^[0-9]{4}$")


class CodeCheckResponse(BaseModel):
    name: str
    status: Literal["setup_pin", "require_pin"]


class GrumpiOut(BaseModel):
    id: int
    trainer_id: Optional[int]
    nombre: str
    ps: int
    PS: int
    n_grumpidex: str
    clase: str
    img_general: Optional[str]
    img_conseguir: Optional[str]
    descripcion: Optional[str]
    ciclo1: Optional[str]
    ciclo2: Optional[str]
    ciclo3: Optional[str]
    ataques: JsonValue
    tipo: str
    acquired_at: Optional[datetime]


class GameProfileOut(BaseModel):
    student_id: int
    name: str
    total_steps: int
    xp: int
    level: int
    battles_won: int
    battles_lost: int
    favorite_grumpi_id: Optional[int]
    last_pack_opened_at: Optional[datetime]
    unlocked_grumpis: List[int]
    grumpis: List[GrumpiOut]


class GameAuthResponse(GameProfileOut):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"
    expires_in: int


class PackResponse(GameProfileOut):
    opened_grumpi_id: int


class StudentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    student_id: int = Field(strict=True, gt=0)


class GrumpiRequest(StudentRequest):
    grumpi_id: int = Field(strict=True, gt=0)


class StepsRequest(StudentRequest):
    source_id: UUID
    total_steps: int = Field(strict=True, ge=0, le=2147483647)


class BattleStartRequest(StudentRequest):
    grumpi_ids: list[StrictInt] = Field(min_length=3, max_length=3)


class BattleTurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(strict=True, ge=0)
    action: Literal["attack", "switch"] = "attack"
    attack_index: Optional[int] = Field(default=None, strict=True, ge=0)
    target_index: Optional[int] = Field(default=None, strict=True, ge=0)

    @model_validator(mode="after")
    def validate_action(self):
        if self.action == "attack" and (self.attack_index is None or self.target_index is not None):
            raise ValueError("Se requiere attack_index para atacar")
        if self.action == "switch" and (self.target_index is None or self.attack_index is not None):
            raise ValueError("Se requiere target_index para cambiar")
        return self


class BattleAttackOut(BaseModel):
    nombre: str
    tipo: str
    damage: int
    dano: int
    efecto: str


class BattleFighterOut(BaseModel):
    id: int
    nombre: str
    tipo: str
    clase: str
    img_general: Optional[str]
    image_url: Optional[str]
    ps: int
    hp: int
    ataques: list[BattleAttackOut]


class BattleEventOut(BaseModel):
    side: Literal["player", "opponent"]
    attack: str
    damage: int
    detail: str = ""
    kind: Literal["attack", "burn", "paralysis", "switch"] = "attack"
    target: Optional[Literal["player", "opponent"]] = None
    effectiveness: Literal["neutral", "super_effective", "not_very_effective"] = "neutral"
    critical: bool = False
    actor_index: Optional[int] = None
    target_index: Optional[int] = None


class BattleOut(BaseModel):
    battle_id: str
    version: int
    status: Literal["active", "win", "loss"]
    player: list[BattleFighterOut]
    opponent: list[BattleFighterOut]
    player_active: int
    opponent_active: int
    last_turn: list[BattleEventOut]
    requires_switch: bool

# Lo que el usuario ENVÍA para registrarse o loguearse
class UserBase(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)

class UserCreate(UserBase):
    password: str = Field(..., min_length=6)

class LeaderboardEntry(BaseModel):
    username: str
    level: int
    battles_won: int

    class Config:
        from_attributes = True

# Lo que el servidor DEVUELVE al Frontend (Nunca devolvemos la contraseña)
class UserOut(UserBase):
    id: int
    level: int
    xp: int
    unlocked_grumpis: List[int]
    favorite_grumpi_id: Optional[int] = None
    last_pack_date: Optional[str] = None
    total_steps: int
    battles_won: int
    battles_lost: int

    class Config:
        from_attributes = True # Permite a Pydantic leer modelos de SQLAlchemy