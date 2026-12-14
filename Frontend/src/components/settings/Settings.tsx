import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type GameProfile } from '../../services/api';
import { getSession } from '../../services/session';
import Footer from '../footer/Footer';
import StepCounterControl from './StepCounterControl';
import MessageModal from '../modal/MessageModal';

const Settings = () => {
  const navigate = useNavigate();
  const [musicVol, setMusicVol] = useState(() => Number(localStorage.getItem('grumpi_music_vol') || '70'));
  const [musicEnabled, setMusicEnabled] = useState(() => localStorage.getItem('grumpi_music_enabled') !== 'false');
  const [profile, setProfile] = useState<GameProfile | null>(null);
  const [error, setError] = useState('');
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const studentId = getSession()?.studentId;

  useEffect(() => {
    localStorage.setItem('grumpi_music_vol', String(musicVol));
    localStorage.setItem('grumpi_music_enabled', String(musicEnabled));
  }, [musicVol, musicEnabled]);

  useEffect(() => {
    if (!studentId) return;
    let active = true;
    api.getUserCollection(String(studentId)).then((data) => {
      if (active) { setProfile(data); setFailed(false); }
    }).catch((err: unknown) => {
      if (active) { setFailed(true); setError(err instanceof Error ? err.message : 'No se pudo cargar el perfil.'); }
    });
    return () => { active = false; };
  }, [studentId, attempt]);

  return (
    <div className="min-h-screen bg-slate-950 p-6 flex flex-col items-center justify-center text-white">
      {error && <MessageModal title="No se pudieron cargar los pasos" message={error} onClose={() => setError('')} />}
      <main className="w-full max-w-lg bg-slate-900 border-2 border-slate-800 rounded-[2.5rem] overflow-hidden">
        <header className="bg-slate-800/50 p-8 flex justify-between items-center">
          <h1 className="text-3xl font-black italic uppercase text-orange-500">Ajustes</h1>
          <button onClick={() => navigate('/')} className="rounded-xl bg-slate-950 px-4 py-2 text-white">Volver</button>
        </header>
        <div className="p-8 space-y-6">
          <div className="flex items-center justify-between gap-4">
            <span className="font-bold">Música</span>
            <button type="button" aria-pressed={musicEnabled} onClick={() => setMusicEnabled(!musicEnabled)}
              className="rounded-xl bg-slate-800 px-4 py-2 font-bold">{musicEnabled ? 'Activada' : 'Desactivada'}</button>
          </div>
          <label className="flex items-center justify-between gap-4">
            <span className="font-bold">Volumen: {musicVol}%</span>
            <input type="range" min="0" max="100" value={musicVol} onChange={(event) => setMusicVol(Number(event.target.value))} className="accent-orange-500" />
          </label>
          <button onClick={() => navigate('/instructions')} className="rounded-xl bg-slate-800 px-4 py-2 font-bold">Instrucciones</button>
          <div className="border-t border-slate-800 pt-6 space-y-4">
            <h2 className="font-black text-emerald-500 uppercase">Exploración física</h2>
            <StepCounterControl />
            {failed ? <div role="alert" className="text-red-300">No se pudieron cargar los pasos. <button onClick={() => { setFailed(false); setAttempt((value) => value + 1); }} className="underline">Reintentar</button></div> : profile
              ? <p className="font-bold text-slate-300">Pasos totales: {profile.total_steps.toLocaleString()}</p>
              : <p role="status" className="text-slate-400">Cargando pasos...</p>}
            <p className="rounded-2xl border border-slate-700 p-4 text-sm text-slate-300">
              La apertura de sobres estará disponible cuando podamos identificar correctamente las cartas de GrumpiApp.
            </p>
          </div>
        </div>
      </main>
      <Footer />
    </div>
  );
};

export default Settings;
