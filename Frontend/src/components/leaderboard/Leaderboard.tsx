import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type LeaderboardEntry } from '../../services/api';

const Leaderboard = () => {
  const navigate = useNavigate();
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [status, setStatus] = useState<'loading' | 'success' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  const username = localStorage.getItem('grumpi_user');

  useEffect(() => {
    let active = true;
    api.getLeaderboard()
      .then((data) => {
        if (active) {
          setEntries(data);
          setStatus('success');
        }
      })
      .catch((error: unknown) => {
        console.error('Error al cargar la clasificación:', error);
        if (active) setStatus('error');
      });
    return () => { active = false; };
  }, [attempt]);

  const retry = () => {
    setStatus('loading');
    setAttempt((previous) => previous + 1);
  };

  return (
    <main className="min-h-screen bg-slate-950 px-4 py-8 font-sans text-white sm:px-8" style={{ paddingTop: 'max(2rem, env(safe-area-inset-top))', paddingBottom: 'max(2rem, env(safe-area-inset-bottom))', paddingLeft: 'max(1rem, env(safe-area-inset-left))', paddingRight: 'max(1rem, env(safe-area-inset-right))' }}>
      <div className="mx-auto w-full max-w-2xl">
        <header className="mb-8 flex items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-black italic uppercase tracking-tighter text-orange-500 sm:text-4xl">Clasificación global</h1>
            <p className="mt-2 text-xs font-bold uppercase tracking-widest text-slate-400">Nivel y victorias</p>
          </div>
          <button type="button" onClick={() => navigate('/')} className="shrink-0 rounded-2xl border border-slate-700 bg-slate-900 px-4 py-3 text-xs font-black uppercase hover:border-orange-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-400">
            Volver
          </button>
        </header>

        {status === 'loading' && <p role="status" className="text-center font-bold text-slate-400">Cargando clasificación...</p>}
        {status === 'error' && (
          <div role="alert" className="rounded-3xl border border-red-500/50 bg-slate-900 p-6 text-center">
            <p>No se pudo cargar la clasificación. Comprueba tu conexión e inténtalo de nuevo.</p>
            <button type="button" onClick={retry} className="mt-4 rounded-xl bg-orange-600 px-5 py-3 text-sm font-black uppercase hover:bg-orange-500 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-orange-400">Reintentar</button>
          </div>
        )}
        {status === 'success' && entries.length === 0 && (
          <p className="rounded-3xl border border-slate-800 bg-slate-900 p-6 text-center text-slate-400">Todavía no hay entrenadores en la clasificación.</p>
        )}
        {status === 'success' && entries.length > 0 && (
          <ol className="space-y-3">
            {entries.map((entry, index) => (
              <li key={entry.username} className={`flex items-center gap-3 rounded-2xl border p-4 sm:gap-6 ${entry.username === username ? 'border-orange-500 bg-orange-950/30' : 'border-slate-800 bg-slate-900/80'}`}>
                <span className="w-10 shrink-0 text-center text-lg font-black text-orange-500" aria-label={`Puesto ${index + 1}`}>#{index + 1}</span>
                <div className="min-w-0 flex-1">
                  <p className="break-all font-black text-white">{entry.username}{entry.username === username && <span className="ml-2 text-xs text-orange-400">(Tú)</span>}</p>
                  <p className="mt-1 text-xs font-bold text-slate-400">Nivel {entry.level}</p>
                </div>
                <div className="shrink-0 text-right">
                  <p className="font-black text-emerald-400">{entry.battles_won.toLocaleString()}</p>
                  <p className="text-xs font-bold text-slate-400">Victorias</p>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>
    </main>
  );
};

export default Leaderboard;
