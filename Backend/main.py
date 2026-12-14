import logging
import traceback

from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

import schemas
from database import engine, get_db, Base
from models.game_profile import GameProfile, GamePinThrottle, GameStepSource, GameStepBudget
from models.battle import GameBattle
from services import battle, game_auth, game_service, userServices


app = FastAPI()
logger = logging.getLogger(__name__)


def log_exception(message: str, exc: Exception) -> None:
    original = getattr(exc, "orig", None)
    trace = traceback.TracebackException.from_exception(exc, capture_locals=False)
    frames = []
    while trace is not None:
        frames.append("Traceback (most recent call last):\n" + "".join(trace.stack.format()) + trace.exc_type.__name__ + "\n")
        trace = trace.__cause__ or (trace.__context__ if not trace.__suppress_context__ else None)
    logger.error(
        "%s: %s; error del controlador: %s; SQLSTATE: %s\n%s",
        message,
        type(exc).__name__,
        type(original).__name__ if original is not None else "no disponible",
        getattr(original, "pgcode", None),
        "\nCaused by:\n".join(reversed(frames)),
    )


origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://localhost",
    "https://grumpis-game.vercel.app",
    "https://grumpis-game-backend.vercel.app",
    "https://grumpis-game-76es3h3co-danigd71-8388s-projects.vercel.app"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"https://(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup_event():
    try:
        Base.metadata.create_all(bind=engine, tables=[GameProfile.__table__, GamePinThrottle.__table__, GameBattle.__table__, GameStepSource.__table__, GameStepBudget.__table__])
    except Exception as e:
        log_exception("Error al inicializar las tablas del juego", e)

@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError):
    log_exception("Error de base de datos", exc)
    return JSONResponse(status_code=503, content={"detail": "Base de datos no disponible"})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    if request.url.path in {"/auth/check-code", "/auth/setup-pin", "/auth/login-pin"}:
        return JSONResponse(
            status_code=422,
            content={"detail": [{"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()]},
        )
    return await request_validation_exception_handler(request, exc)


@app.post("/auth/check-code", response_model=schemas.CodeCheckResponse)
def check_code(data: schemas.CodeRequest, db: Session = Depends(get_db)):
    return game_auth.check_code(db, data.code)


def auth_response(db: Session, student_id: int, pin_hash: str):
    if db.get(GameProfile, student_id) is None or not pin_hash:
        raise HTTPException(status_code=401, detail="Sesión inválida o caducada")
    return {
        **game_service.get_profile(db, student_id),
        "access_token": game_auth.issue_token(student_id, pin_hash),
        "token_type": "Bearer",
        "expires_in": game_auth.TOKEN_MAX_AGE,
    }


@app.post("/auth/setup-pin", response_model=schemas.GameAuthResponse)
def setup_pin(data: schemas.PinRequest, db: Session = Depends(get_db)):
    student, pin_hash = game_auth.setup_pin(db, data.code, data.pin)
    return auth_response(db, student.id, pin_hash)


@app.post("/auth/login-pin", response_model=schemas.GameAuthResponse)
def login_pin(data: schemas.PinRequest, db: Session = Depends(get_db)):
    student, pin_hash = game_auth.login_pin(db, data.code, data.pin)
    return auth_response(db, student.id, pin_hash)

# ENDPOINT DE LOGIN
@app.post("/login")
def login(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    user = userServices.authenticate_user(db, user_data)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, 
            detail="ID de Entrenador o contraseña incorrectos"
        )
    
    return user

# ENDPOINT REGISTRO
@app.post("/register", response_model=schemas.UserOut) 
def register(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = userServices.get_user_by_username(db, user.username)
    if db_user:
        raise HTTPException(status_code=400, detail="El ID de Entrenador ya está en uso")
    return userServices.create_user(db, user)

# ENDPOINT OBTENER COLECCIÓN
@app.get("/user/collection/{student_id}", response_model=schemas.GameProfileOut)
def get_collection(student_id: int, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    game_auth.require_owner(student_id, authenticated_id)
    return game_service.get_profile(db, student_id)

@app.get("/leaderboard", response_model=list[schemas.LeaderboardEntry])
def get_leaderboard(db: Session = Depends(get_db)):
    try:
        return userServices.get_leaderboard(db)
    except SQLAlchemyError as exc:
        log_exception("Error al consultar la clasificación", exc)
        raise HTTPException(status_code=503, detail="No se pudo consultar la clasificación") from exc


# ENDPOINT AÑADIR FAVORITO
@app.post("/user/favorite")
def set_favorite(data: schemas.GrumpiRequest, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    game_auth.require_owner(data.student_id, authenticated_id)
    game_service.set_favorite(db, data.student_id, data.grumpi_id)
    return {"status": "updated", "favorite_id": data.grumpi_id}


# ENDPOINT AÑADIR CARTA GRUMPI 
@app.post("/user/add-grumpi", response_model=schemas.PackResponse)
def add_grumpi_to_user(data: schemas.StudentRequest, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    game_auth.require_owner(data.student_id, authenticated_id)
    return game_service.open_pack(db, data.student_id)


# ENDPOINT PARA OBTENER PASOS DEL USUARIO
@app.patch("/user/update-steps")
def update_steps(data: schemas.StepsRequest, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    game_auth.require_owner(data.student_id, authenticated_id)
    return game_service.update_steps(db, data.student_id, str(data.source_id), data.total_steps)

# ENDPOINT DE ESTADÍSTICAS DE COMBATE
@app.post("/update-battle-stats/{student_id}")
def update_battle_stats(student_id: int, authenticated_id: int = Depends(game_auth.current_student_id)):
    game_auth.require_owner(student_id, authenticated_id)
    raise HTTPException(status_code=410, detail="Registra los resultados mediante el combate en el servidor")


@app.post("/battle/start", response_model=schemas.BattleOut)
def start_battle(data: schemas.BattleStartRequest, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    game_auth.require_owner(data.student_id, authenticated_id)
    return battle.start(db, data.student_id, data.grumpi_ids)


@app.get("/battle/{battle_id}", response_model=schemas.BattleOut)
def get_battle(battle_id: str, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    return battle.get(db, authenticated_id, battle_id)


@app.post("/battle/{battle_id}/turn", response_model=schemas.BattleOut)
def battle_turn(battle_id: str, data: schemas.BattleTurnRequest, authenticated_id: int = Depends(game_auth.current_student_id), db: Session = Depends(get_db)):
    return battle.turn(db, authenticated_id, battle_id, data.version, data.action, data.attack_index, data.target_index)