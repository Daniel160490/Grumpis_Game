from sqlalchemy import JSON, Column, ForeignKey, Integer, String

from database import Base
from models.shared import students


class GameBattle(Base):
    __tablename__ = "game_battles"

    id = Column(String(36), primary_key=True)
    student_id = Column(Integer, ForeignKey(students.c.id, ondelete="CASCADE"), nullable=False, index=True)
    version = Column(Integer, nullable=False, default=0)
    status = Column(String(10), nullable=False, default="active")
    state = Column(JSON, nullable=False)
