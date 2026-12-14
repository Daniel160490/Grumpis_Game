from sqlalchemy import JSON, Column, DateTime, Integer, MetaData, String, Table, Text


shared_metadata = MetaData()

students = Table(
    "students", shared_metadata,
    Column("id", Integer, primary_key=True),
    Column("nombre", String(100), nullable=False),
    Column("access_code", String(12)),
)

student_credentials = Table(
    "student_credentials", shared_metadata,
    Column("id", Integer, primary_key=True),
    Column("student_id", Integer, nullable=False, unique=True),
    Column("pin_hash", String(255), nullable=False),
    Column("pin_encrypted", Text),
)

grumpis = Table(
    "grumpis", shared_metadata,
    Column("id", Integer, primary_key=True),
    Column("trainer_id", Integer),
    Column("nombre", String(50), nullable=False),
    Column("ps", Integer, nullable=False),
    Column("n_grumpidex", String(10), nullable=False),
    Column("clase", String(20), nullable=False),
    Column("img_general", String(255)),
    Column("img_conseguir", String(255)),
    Column("descripcion", Text),
    Column("ciclo1", Text),
    Column("ciclo2", Text),
    Column("ciclo3", Text),
    Column("ataques", JSON, nullable=False),
    Column("tipo", String(20), nullable=False),
)

student_grumpis = Table(
    "student_grumpis", shared_metadata,
    Column("id", Integer, primary_key=True),
    Column("student_id", Integer, nullable=False),
    Column("grumpi_id", Integer, nullable=False),
    Column("acquired_at", DateTime, nullable=True),
)
