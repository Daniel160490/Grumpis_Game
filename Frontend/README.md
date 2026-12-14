# 🛡️ Grumpi: The Game (v2.0.26-STABLE)

### **Grumpi Network Protocol • Trading Card Game (TCG) & Move-to-Earn**

![React](https://img.shields.io/badge/Frontend-React_18-61DAFB?style=for-the-badge&logo=react)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=for-the-badge&logo=fastapi)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?style=for-the-badge&logo=sqlite)
![Tailwind](https://img.shields.io/badge/Styling-Tailwind_CSS-38B2AC?style=for-the-badge&logo=tailwind-css)

**Grumpi** combina cartas coleccionables y actividad física. La aplicación Android puede registrar pasos para ganar experiencia; los sobres tienen una espera independiente de 24 horas.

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

Para desplegar en Vercel, configura `Frontend` como raíz del proyecto y `VITE_API_URL` con la URL HTTPS del servicio Render, sin incluir secretos. Configura también `VITE_APP_DOWNLOAD_URL` con la URL HTTP(S) de descarga de la APK o de la tienda: el navegador muestra un aviso cerrable y, si falta el enlace, informa de que no está disponible. Vercel ejecuta `npm run build`, publica `dist` y utiliza `vercel.json` para redirigir las rutas de la SPA a `index.html`. Configura las variables también en los entornos Preview que las necesiten y vuelve a desplegar tras modificarlas. Sin `VITE_API_URL` se conserva el backend anterior como alternativa.

### Acceso de GrumpiApp

Se accede con el código de alumno, respetando mayúsculas y minúsculas, y un PIN de cuatro dígitos. En el primer acceso se confirma el PIN antes de guardarlo. La sesión contiene el identificador, nombre y token, y se almacena en `localStorage` hasta su caducidad o cierre de sesión; el código y el PIN no se almacenan. No se deben usar dispositivos compartidos sin cerrar sesión.

El perfil y los pasos nativos utilizan el perfil autenticado de GrumpiApp. El navegador no cuenta pasos; los antiguos pasos web pendientes no se migran automáticamente. El combate usa las cartas reales de GrumpiApp y los endpoints `/battle/` del backend; necesita al menos tres Grumpis y se puede recuperar recargando la página de la arena. La biblioteca y los sobres siguen temporalmente deshabilitados. La clasificación existente solo contiene cuentas antiguas y también está deshabilitada para evitar confusiones.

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

En Ajustes, el contador Android se activa expresamente y solicita permisos de actividad física y notificaciones cuando son necesarios. Utiliza el detector de pasos del dispositivo mediante un servicio en primer plano con notificación persistente; no todos los dispositivos tienen ese sensor. Se necesita conexión al activarlo; solo cuenta desde entonces y vincula los pasos a esa cuenta. Se detiene al cerrar sesión y, al caducar, deja de contar como máximo en el siguiente evento del sensor.

Los pasos pendientes quedan guardados en el dispositivo para la misma cuenta y se reintentan al abrir o recuperar la aplicación y cada 30 segundos mientras la vista está activa. El servicio cuenta en segundo plano, pero no envía datos HTTP por sí solo. Android puede detenerlo y no se reinicia automáticamente tras apagar el dispositivo o forzar el cierre. El servidor concede 1 XP por cada 100 pasos totales y limita la velocidad aceptada; un exceso queda pendiente para reintentarse más tarde. Los sobres dependen de la espera de 24 horas, no de los pasos, y su apertura en la interfaz sigue deshabilitada.

Sin `VITE_API_URL`, la aplicación Android usa el backend publicado. El backend actualizado permite el origen `https://localhost` de Capacitor y debe desplegarse junto con el frontend actualizado para aceptar el nuevo contrato de pasos.

### 1. Clonar el repositorio

```bash
git clone [https://github.com/tu-usuario/grumpis-game.git](https://github.com/tu-usuario/grumpis-game.git)
cd grumpis-game

Comando para arrancar backend:

python -m uvicorn main:app --reload
```
