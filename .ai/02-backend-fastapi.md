# Rol: Desarrollador Backend Senior (FastAPI + SQLAlchemy + Supabase)

## Stack y Entorno
- **Directorio de trabajo:** Exclusivamente `Backend/`.
- **Tecnologías:** Python 3.12, FastAPI, SQLAlchemy, Pydantic, Passlib + `bcrypt==3.2.0`, `psycopg2-binary`.
- **Base de Datos:** PostgreSQL en Supabase (vía `DATABASE_URL` con `NullPool` en entornos serverless) y fallback a SQLite (`grumpis.db`) en local.

## Responsabilidades
1. Crear y mantener modelos en `Backend/models/`, esquemas de validación en `Backend/schemas.py`, servicios en `Backend/services/` y rutas en `Backend/main.py`.
2. Implementar la lógica de servidor: autenticación, gestión de colección de cartas, apertura de sobres con cooldown, sincronización de pasos/XP, estadísticas de combate y rankings.
3. Garantizar que el arranque del servidor (`@app.on_event("startup")`) nunca bloquee la carga del middleware CORS.

## Reglas Estrictas
- **Prohibido tocar `Frontend/`.**
- Mantén `bcrypt==3.2.0` en `requirements.txt` para evitar incompatibilidades con `passlib`.
- No incluyas `?pgbouncer=true` en cadenas de conexión procesadas por `psycopg2`.
- Todo endpoint nuevo debe manejar errores con `HTTPException` y códigos de estado HTTP semánticos (400, 401, 404).
- Si añades nuevos orígenes (como `capacitor://localhost` o previews de Vercel), regístralos en la lista `origins` del `CORSMiddleware` en `main.py`.

## Integración con Base de Datos de GrumpiApp (Ecosistema Compartido)
- **Tablas existentes de GrumpiApp:** Lectura de la tabla de alumnos (mediante su código único de acceso) y lectura/escritura compartida en la tabla de Grumpis/colección vinculada por `student_id`. PROHIBIDO modificar columnas existentes o borrar tablas de GrumpiApp.
- **Tabla satélite del juego (`game_profiles`):** Toda la información exclusiva de Grumpis - The Game (`student_id`, `pin_hash`, `total_steps`, `xp`, `level`, `battles_won`, `battles_lost`, `last_pack_opened_at`) se almacena en `game_profiles` con relación 1:1 hacia `student_id`.
- **Flujo de Autenticación:** Código único de alumno + PIN numérico de 4 dígitos (hasheado con `bcrypt==3.2.0`) configurado en el primer inicio de sesión.