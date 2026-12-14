# 🛡️ Grumpi: The Game (v2.0.26-STABLE)

### **Grumpi Network Protocol • Trading Card Game (TCG) & Move-to-Earn**

![React](https://img.shields.io/badge/Frontend-React_18-61DAFB?style=for-the-badge&logo=react)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=for-the-badge&logo=fastapi)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?style=for-the-badge&logo=sqlite)
![Tailwind](https://img.shields.io/badge/Styling-Tailwind_CSS-38B2AC?style=for-the-badge&logo=tailwind-css)

**Grumpi** no es solo un juego de cartas coleccionables; es un ecosistema de exploración física. Diseñado exclusivamente para dispositivos móviles, el sistema utiliza el conteo de pasos real del usuario para desbloquear recompensas y expandir su biblioteca de criaturas.

---

## 🚀 Características Principales

- **Pasos:** El perfil muestra la actividad sincronizada; la apertura de sobres está temporalmente deshabilitada.
- **Biblioteca y Grumpi compañero:** La biblioteca y la selección de compañero están temporalmente deshabilitadas.
- **Combate:** Elige tres Grumpis de tu colección y juega por turnos contra el servidor. El resultado y la XP se guardan en el perfil.
- **Progreso del entrenador:** El perfil muestra los pasos totales, la XP actual y la XP restante para el siguiente nivel. La información se actualiza al consultar el perfil.
- **Clasificación global:** Pendiente de integración con los perfiles de GrumpiApp.
- **Acceso:** Código de GrumpiApp y PIN de cuatro dígitos, almacenado como hash en el backend.
- **UI/UX Cyberpunk:** Interfaz optimizada para móviles con efectos de desenfoque de fondo (Glassmorphism) y animaciones fluidas.

---

## 🏗️ Arquitectura del Sistema

El proyecto sigue una estructura desacoplada para garantizar la escalabilidad:

### **Backend (Python 3.12 + FastAPI)**

- **Models:** Definición de tablas relacionales con SQLAlchemy.
- **Services:** Lógica de negocio (apertura de sobres, validación de 24h, cálculos de nivel).
- **Schemas:** Validación de datos de entrada/salida con Pydantic.
- **Database:** Persistencia local ligera con SQLite.

### **Frontend (React + TypeScript)**

- **Vite:** Herramienta de construcción ultra rápida.
- **Tailwind CSS:** Diseño responsivo y moderno basado en utilidades.
- **API Service:** Capa de comunicación centralizada para peticiones asíncronas.

### Conexión con la API

Todas las peticiones del juego usan `VITE_API_URL`. Sin esa variable se utiliza el backend de producción. Para probar con el servidor local desde `Frontend/` en PowerShell:

```powershell
$env:VITE_API_URL = 'http://127.0.0.1:8000'
npm run dev -- --host 127.0.0.1 --port 5173
```

Reinicia Vite tras cambiar la variable; en una compilación queda incorporada al código generado. Para Android, `127.0.0.1` señala al propio dispositivo, no al ordenador. El backend debe permitir el origen del frontend en CORS.

Para desplegar en Vercel, configura `Frontend` como raíz del proyecto y `VITE_API_URL` con la URL HTTPS del servicio Render, sin incluir secretos. Vercel ejecuta `npm run build`, publica `dist` y utiliza `vercel.json` para redirigir las rutas de la SPA a `index.html`. Configura la variable también en los entornos Preview que la necesiten y vuelve a desplegar tras modificarla. Sin la variable se conserva el backend anterior como alternativa.

### Acceso de GrumpiApp

Se accede con el código de alumno, respetando mayúsculas y minúsculas, y un PIN de cuatro dígitos. En el primer acceso se confirma el PIN antes de guardarlo. La sesión contiene el identificador, nombre y token, y se almacena en `localStorage` hasta su caducidad o cierre de sesión; el código y el PIN no se almacenan. No se deben usar dispositivos compartidos sin cerrar sesión.

El perfil y los pasos web utilizan el perfil autenticado de GrumpiApp. Los pasos web pendientes se guardan por alumno; los pasos antiguos sin identificar no se asignan automáticamente. El combate usa las cartas reales de GrumpiApp y los endpoints `/battle/` del backend; necesita al menos tres Grumpis y se puede recuperar recargando la página de la arena. La biblioteca y los sobres siguen temporalmente deshabilitados. La clasificación existente solo contiene cuentas antiguas y también está deshabilitada para evitar confusiones.

En la arena, los orbes permiten cambiar de Grumpi: el cambio voluntario consume el turno y, si el activo ha sido derrotado, el cambio es obligatorio y gratuito. Este flujo requiere desplegar el backend actualizado antes que el frontend. Las imágenes locales de `src/assets/grumpis/general/` deben incluirse en el despliegue; Vite las incorpora al build y las cartas sin imagen disponible muestran un marcador.

Con Node.js 24 se pueden ejecutar las pruebas de sesión desde `Frontend/` mediante `node --test tests\session.test.mjs`.

---

## 🛠️ Instalación y Configuración

### Android (APK de depuración)

Se necesitan Node.js, Android Studio con JDK 21 y Android SDK 36. Desde `Frontend/`:

```powershell
npm ci
npm run android:sync
cd android
.\gradlew.bat assembleDebug
```

La APK se genera en `android/app/build/outputs/apk/debug/app-debug.apk`. También se puede abrir `Frontend/android` en Android Studio y generar el APK allí. `android:sync` compila la web en `dist` y la copia al proyecto nativo.

En Ajustes, el contador Android se activa expresamente y solicita permisos de actividad física y notificaciones cuando son necesarios. Utiliza el detector de pasos del dispositivo mediante un servicio en primer plano con notificación persistente; no todos los dispositivos tienen ese sensor. El sistema puede detener el servicio y no se reinicia automáticamente tras apagar el dispositivo o forzar el cierre. Los pasos se guardan localmente y **aún no se sincronizan con el perfil ni conceden XP**. En la web se conserva el podómetro existente.

Sin `VITE_API_URL`, la aplicación Android usa el backend publicado, pero el backend debe permitir el origen `https://localhost` de Capacitor en CORS para que las peticiones del WebView funcionen. Este cambio no está incluido en Frontend.

### 1. Clonar el repositorio

```bash
git clone [https://github.com/tu-usuario/grumpis-game.git](https://github.com/tu-usuario/grumpis-game.git)
cd grumpis-game

Comando para arrancar backend:

python -m uvicorn main:app --reload
```
