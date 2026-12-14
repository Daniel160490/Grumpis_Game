import { Routes, Route, Navigate } from 'react-router-dom';
import Home from './components/home/Home';
import Profile from './components/profile/Profile';
import Settings from './components/settings/Settings';
import Login from './components/login/Login';
import { pedometer } from './services/pedometer';
import { isAndroidStepCounterAvailable } from './services/StepCounter';
import { Capacitor } from '@capacitor/core';
import { useEffect, useRef, useState } from 'react';
import Instructions from './components/instructions/Instructions';
import PrePlay from './components/prePlay/PrePlay';
import Play from './components/play/Play';
import DownloadBanner from './components/home/DownloadBanner';
import backgroundMusic from './assets/audio/Grumpi.mp3';
import { clearSession, getSession, SESSION_EVENT } from './services/session';

// Componente Portero (ProtectedRoute)
const ProtectedRoute = ({ children }: { children: React.ReactNode }) => {
  const user = getSession();

  // Si no hay usuario en el sistema, mandamos al LOGIN
  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return <>{children}</>;
};

const Unavailable = ({ ranking = false }: { ranking?: boolean }) => (
  <main className="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
    <div className="w-full max-w-md rounded-3xl border-2 border-slate-800 bg-slate-900 p-8 text-center">
      <h1 className="text-2xl font-black text-orange-500">Aún no disponible</h1>
      <p className="mt-4 text-slate-300">{ranking
        ? 'La clasificación disponible corresponde a las cuentas anteriores, no a los perfiles de GrumpiApp.'
        : 'Estamos preparando las cartas de GrumpiApp para que se muestren correctamente en el juego.'}</p>
      <a href="/" className="inline-block mt-6 rounded-xl bg-orange-600 px-6 py-3 font-black text-white">Volver al menú</a>
    </div>
  </main>
);

function App() {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [session, setSession] = useState(getSession);

  useEffect(() => {
    const updateSession = () => setSession(getSession());
    window.addEventListener(SESSION_EVENT, updateSession);
    window.addEventListener('storage', updateSession);
    return () => {
      window.removeEventListener(SESSION_EVENT, updateSession);
      window.removeEventListener('storage', updateSession);
    };
  }, []);

  useEffect(() => {
    if (!session) {
      if (localStorage.getItem('grumpi_session')) clearSession();
      return;
    }
    const timer = window.setTimeout(() => {
      if (!getSession()) clearSession();
    }, Math.max(0, session.expiresAt - Date.now()));
    return () => window.clearTimeout(timer);
  }, [session]);

  useEffect(() => {
    if (!Capacitor.isNativePlatform() || !isAndroidStepCounterAvailable()) return;
    let active = true;
    let handle: { remove: () => Promise<void> } | undefined;
    const sync = () => { void pedometer.reconcile().catch(error => pedometer.reportError(error)); };
    void pedometer.listen().then(listener => {
      if (active) handle = listener;
      else void listener.remove();
    }).catch(error => pedometer.reportError(error));
    sync();
    const interval = window.setInterval(sync, 30000);
    window.addEventListener('focus', sync);
    return () => {
      active = false;
      if (handle) void handle.remove();
      window.clearInterval(interval);
      window.removeEventListener('focus', sync);
    };
  }, [session?.studentId, session?.token]);

  useEffect(() => {
    // Inicializar el audio si no existe
    if (!audioRef.current) {
      audioRef.current = new Audio(backgroundMusic);
      audioRef.current.loop = true;
    }

    const updateAudio = () => {
      const isEnabled = localStorage.getItem('grumpi_music_enabled') !== 'false';
      const volume = parseInt(localStorage.getItem('grumpi_music_vol') || '70');

      if (audioRef.current) {
        audioRef.current.volume = volume / 100;
        if (isEnabled) {
          // El navegador requiere una interacción previa para el play()
          audioRef.current.play().catch(() => {
            console.log("Esperando interacción para iniciar música...");
          });
        } else {
          audioRef.current.pause();
        }
      }
    };

    // Actualizar audio al cargar
    updateAudio();

    // Escuchar cambios desde otras pestañas o componentes (como Settings)
    window.addEventListener('storage', updateAudio);

    // También podemos usar un pequeño intervalo para detectar cambios locales 
    // de localStorage si no usamos Context API
    const interval = setInterval(updateAudio, 500);

    return () => {
      window.removeEventListener('storage', updateAudio);
      clearInterval(interval);
    };
  }, []);


  return (
    // Quitamos el <BrowserRouter> de aquí porque ya está en main.tsx
    <><DownloadBanner /><Routes>
      {/* --- RUTA PÚBLICA --- */}
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Navigate to="/login" replace />} />


      {/* --- RUTAS PROTEGIDAS --- */}
      <Route path="/" element={
        <ProtectedRoute>
          <Home />
        </ProtectedRoute>
      } />

      <Route path="/profile" element={
        <ProtectedRoute>
          <Profile />
        </ProtectedRoute>
      } />

      <Route path="/leaderboard" element={
        <ProtectedRoute>
          <Unavailable ranking />
        </ProtectedRoute>
      } />

      <Route path="/library" element={
        <ProtectedRoute>
          <Unavailable />
        </ProtectedRoute>
      } />

      <Route path="/settings" element={
        <ProtectedRoute>
          <Settings />
        </ProtectedRoute>
      } />

      <Route path="/preplay" element={
        <ProtectedRoute>
          <PrePlay />
        </ProtectedRoute>
      } />

      <Route path="/play" element={<Navigate to="/preplay" replace />} />
      <Route path="/play/:battleId" element={
        <ProtectedRoute>
          <Play />
        </ProtectedRoute>
      } />

      <Route path="/instructions" element={
        <ProtectedRoute>
          <Instructions />
        </ProtectedRoute>
      } />

      {/* Redirección por defecto si la ruta no existe */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes></>
  );
}

export default App;