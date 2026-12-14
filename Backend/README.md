# Backend del juego

## Base de datos y autenticación

`DATABASE_URL` debe apuntar a la misma base de datos que GrumpiApp. Se consultan las tablas existentes `students` (`id`, `nombre`, `access_code`), `student_credentials`, `grumpis` y `student_grumpis`; no se crean ni se modifican sus columnas. El arranque crea las tablas propias `game_profiles`, `game_auth_attempts`, `game_battles`, `game_step_sources` y `game_step_budgets` si no existen. El despliegue necesita permiso para crearlas, incluso si existía la tabla anterior `game_pin_throttles`; esta última se conserva sin modificar y sus intentos pendientes no se trasladan. `create_all` no migra tablas existentes: comprueba los permisos y aplica las migraciones necesarias antes de desplegar.

Configura `GAME_AUTH_SECRET` con una clave aleatoria de al menos 32 bytes, idéntica en todas las instancias y persistente entre reinicios. No la guardes en el repositorio. Sin ella no se crean sesiones. Se reutiliza el PIN compartido de GrumpiApp y se limita a cinco intentos por alumno cada 15 minutos, incluso antes de crear su perfil de juego. El código de acceso debe tratarse como secreto: quien lo conozca puede configurar inicialmente el PIN compartido.

## Despliegue en Render

Configura un Web Service Python con raíz `Backend`, build `pip install -r requirements.txt` y start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Define `DATABASE_URL` y `GAME_AUTH_SECRET` en las variables de entorno de Render; no uses SQLite local para persistencia en producción. La base compartida y los permisos para las tablas propias deben estar disponibles al arrancar.

CORS permite `localhost:5173`, `127.0.0.1:5173`, `https://localhost` de Capacitor y cualquier subdominio HTTPS de `vercel.app`, incluidos proyectos de terceros. Como se permiten credenciales, limita estos orígenes a los de confianza antes de usar autenticación basada en cookies.

## Contrato de la API

- `POST /auth/check-code`: `{ "code": "..." }` devuelve `{ "name": "...", "status": "setup_pin" | "require_pin" }`. La búsqueda elimina únicamente los espacios exteriores y distingue mayúsculas y minúsculas; se debe introducir el código completo. Si hay más de una coincidencia exacta, devuelve 409 sin seleccionar alumno. La misma búsqueda se aplica a la configuración y al inicio de sesión.
- `POST /auth/setup-pin` y `POST /auth/login-pin`: `{ "code": "...", "pin": "0123" }` devuelven el perfil, `access_token`, `token_type` y `expires_in`. Un PIN incorrecto devuelve 401; si ya está configurado, la configuración devuelve 409. Se verifican hashes Werkzeug y bcrypt existentes en `student_credentials`. Los PIN nuevos usan scrypt compatible con GrumpiApp.
- El perfil contiene `student_id`, `name`, `total_steps`, `xp`, `level`, `battles_won`, `battles_lost`, `favorite_grumpi_id`, `last_pack_opened_at`, `unlocked_grumpis` y `grumpis`. `unlocked_grumpis` conserva los IDs numéricos; `grumpis` incluye las columnas compartidas de cada carta, `acquired_at` y `PS` como alias de `ps`. Los IDs son los de `grumpis`, no los números de la Grumpidex.
- Los siguientes endpoints requieren `Authorization: Bearer <access_token>` y solo permiten acceder al alumno de esa sesión:
  - `GET /user/collection/{student_id}`
  - `POST /user/favorite`: `{ "student_id": 1, "grumpi_id": 42 }`, siempre que el Grumpi ya pertenezca al alumno.
  - `POST /user/add-grumpi`: `{ "student_id": 1 }`. El servidor elige una entrada disponible entre las Grumpidex `001`–`160`, aplica una espera de 24 horas y devuelve el perfil más `opened_grumpi_id`. Los duplicados no se añaden otra vez.
  - `PATCH /user/update-steps`: `{ "student_id": 1, "source_id": "<UUID>", "total_steps": 0 }` registra una fuente nueva. Los envíos siguientes usan el mismo UUID y un total acumulado no decreciente. La respuesta incluye `accepted_total`, `total_steps`, `xp`, `level`, `xp_to_next_level`, `pack_ready`, `pack_available_at` y `pack_wait_seconds`. Repetir un total no duplica pasos; una fuente ajena o un contador decreciente se rechaza. El contrato anterior con `steps` ya no se admite: despliega frontend y backend actualizados de forma coordinada.
  - `POST /battle/start`: `{ "student_id": 1, "grumpi_ids": [42, 77, 99] }`. Exige tres Grumpis distintos de la colección. El servidor elige tres rivales del catálogo y guarda una instantánea del combate.
  - `GET /battle/{battle_id}` recupera el estado del combate propio, incluso después de perder una respuesta.
  - `POST /battle/{battle_id}/turn`: `{ "version": 0, "attack_index": 0 }` ataca; opcionalmente se puede indicar `"action": "attack"`. Para cambiar de carta, envía `{ "version": 0, "action": "switch", "target_index": 1 }`, con índice de equipo desde cero. El cambio voluntario consume turno y el rival responde. Si el activo cae y quedan cartas con PS, `requires_switch` es `true`: el jugador debe cambiar y ese cambio es gratuito. El rival cambia automáticamente. La partida termina cuando no quedan cartas con PS en un equipo.
  - La respuesta incluye `battle_id`, `version`, `status` (`active`, `win` o `loss`), equipos `player` y `opponent`, índices `player_active` y `opponent_active`, `requires_switch` y `last_turn`. Cada evento indica `kind`, `side`, `target`, `actor_index`, `target_index`, `damage`, `detail`, `effectiveness` (`neutral`, `super_effective`, `not_very_effective`) y `critical` (actualmente siempre `false`). La versión aumenta por acción; una versión antigua o un combate finalizado devuelve 409. Los registros antiguos pueden carecer de índices de evento.
  - `POST /update-battle-stats/{student_id}` devuelve 410: ya no acepta resultados enviados por el cliente.

Las cartas incluyen `img_general` e `image_url` iguales: las rutas relativas de Supabase se devuelven con `/` inicial para servirlas desde el frontend; las URL HTTP(S) y los valores nulos se conservan. Se admiten arrays JSON, cadenas JSON y texto con una línea `nombre | dano | tipo | efecto` por ataque. Cada ataque devuelve `nombre`, `tipo`, `dano`, `damage` (alias compatible) y `efecto`. El daño puede venir en `dano`, `daño`, `damage` o al comienzo de `efecto`, por ejemplo `20 daño + cura 10`. Los ataques sin daño pueden tener un efecto. Si la lista está vacía o es nula, se generan dos ataques del tipo de la carta con daño de 10 % y 20 % de sus PS, redondeado hacia abajo y con mínimo 1. Si existe un solo ataque real, se devuelve 503 en vez de inventar el segundo. Los combates ya iniciados conservan su instantánea anterior.

Se admiten efectos combinados separados por `+`, `;` o `y`: `cura 10` (también `se cura 10ps`), `quema`, `paraliza`, `robo de vida`, `robo de vida 20`, `robo de vida 50%` y `bonificación elemental x1.5`. El texto original permanece en `efecto`; los formatos o efectos no reconocidos devuelven 503 sin consumir el turno. La curación no supera los PS máximos; el robo sin cantidad cura el 50 % del daño real; la quemadura resta hasta 15 PS al inicio de cada turno del afectado durante tres turnos y la parálisis le hace perder el siguiente turno. La bonificación multiplica el daño de ese ataque. El detalle se devuelve en `last_turn[].detail`, conservando `side`, `attack` y `damage`; los estados se guardan en la instantánea del servidor. La tabla provisional es Fuego > Vida > Tierra > Rayo > Agua > Fuego, con ventaja ×1,5 y desventaja ×0,5; Luz y Oscuridad tienen ventaja mutua; los demás cruces son neutros. El daño positivo se redondea hacia abajo, con mínimo 1.

La victoria concede 100 XP y la derrota 20 XP, con el umbral anterior de `nivel * 1000`. Estado y recompensa se confirman juntos; los turnos concurrentes con la misma versión no pueden duplicarla. Las sesiones duran ocho horas. Los pasos conceden 1 XP por cada 100 pasos totales. Se aplica un presupuesto compartido por alumno de 250 pasos por minuto transcurrido, con un margen inicial de 500; si se supera, la petición devuelve 429 y puede reintentarse más tarde. Los pasos proceden del cliente: el token protege la identidad y el límite mitiga abusos, pero el servidor no puede verificar que las mediciones procedan realmente de un sensor.

Los usuarios antiguos de `users` no se migran ni se vinculan automáticamente. `/login`, `/register` y `/leaderboard` continúan perteneciendo al sistema anterior; no crean sesiones del juego vinculadas a GrumpiApp. El arranque no crea la tabla antigua `users` en bases nuevas; estos endpoints necesitan que ya exista. En la base de Supabase inspeccionada no existe esa tabla y esos endpoints devuelven 503. Los cambios de contrato requieren adaptar el frontend por separado.

El PIN creado desde el juego permite iniciar sesión en GrumpiApp, pero no se rellena `pin_encrypted`: el panel docente no podrá mostrar ese PIN hasta que se configure desde GrumpiApp. No se copia ni se expone la clave de cifrado de GrumpiApp. Los cambios de PIN compartido invalidan los tokens del juego.

Al crear un `game_profile` se copia el hash compartido a `game_profiles.pin_hash` para compatibilidad con esquemas que lo exigen. La autenticación y la invalidación de sesiones dependen exclusivamente de `student_credentials`; la copia no se actualiza al cambiar el PIN y nunca se devuelve. Un PIN antiguo exclusivo del juego no se migra automáticamente. Las nuevas capturas guardan `acquired_at` en UTC, como GrumpiApp.

Los errores registran las tramas de la traza y sus causas, el tipo y el SQLSTATE, sin incluir mensajes ni valores de parámetros que puedan contener códigos o credenciales.

## Pruebas

Desde `Backend/`:

```powershell
python -m pip install -r requirements.txt -r tests/requirements.txt
python -m unittest discover -s tests -p "test_*.py" -v
```

Por defecto, las pruebas usan SQLite en memoria con tablas compartidas simuladas y no acceden a la base de datos de GrumpiApp.

Para comprobar PostgreSQL real, configura `DATABASE_URL` y ejecuta explícitamente:

```powershell
$env:RUN_SUPABASE_INTEGRATION = '1'
python -m unittest discover -s tests -p "test_supabase_integration.py" -v
Remove-Item Env:\RUN_SUPABASE_INTEGRATION
```

La suite comprueba el esquema y un código real con consultas de solo lectura, y ejecuta el ciclo de autenticación y colección en tablas PostgreSQL temporales con datos ficticios. También prueba un alumno real con colección mediante un hash de prueba dentro de una transacción revertida; bloquea las filas implicadas y comprueba la restauración, pero no verifica su PIN real. El ciclo opcional de alta sobre un alumno real requiere uno sin credencial ni perfil. Si faltan alumnos adecuados o `game_auth_attempts`, se omiten los ciclos correspondientes. Las pruebas usan un secreto temporal sin modificar el entorno de despliegue. Deben ejecutarse solo con autorización para probar la base configurada.
