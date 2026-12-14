from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from database import Base
from models.shared import grumpis, students


class GameProfile(Base):
    __tablename__ = "game_profiles"

    student_id = Column(Integer, ForeignKey(students.c.id, ondelete="CASCADE"), primary_key=True)
    pin_hash = Column(String(255), nullable=True)
    total_steps = Column(Integer, nullable=False, default=0, server_default="0")
    xp = Column(Integer, nullable=False, default=0, server_default="0")
    level = Column(Integer, nullable=False, default=1, server_default="1")
    battles_won = Column(Integer, nullable=False, default=0, server_default="0")
    battles_lost = Column(Integer, nullable=False, default=0, server_default="0")
    favorite_grumpi_id = Column(Integer, ForeignKey(grumpis.c.id, ondelete="SET NULL"), nullable=True)
    last_pack_opened_at = Column(DateTime(timezone=True), nullable=True)


class GamePinThrottle(Base):
    __tablename__ = "game_auth_attempts"

    student_id = Column(Integer, ForeignKey(students.c.id, ondelete="CASCADE"), primary_key=True)
    attempts = Column(Integer, nullable=False)
    window_started_at = Column(DateTime(timezone=True), nullable=False)


class GameStepSource(Base):
    __tablename__ = "game_step_sources"

    source_id = Column(String(36), primary_key=True)
    student_id = Column(Integer, ForeignKey(students.c.id, ondelete="CASCADE"), nullable=False, index=True)
    total = Column(Integer, nullable=False, default=0)


class GameStepBudget(Base):
    __tablename__ = "game_step_budgets"

    student_id = Column(Integer, ForeignKey(students.c.id, ondelete="CASCADE"), primary_key=True)
    available = Column(Integer, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
