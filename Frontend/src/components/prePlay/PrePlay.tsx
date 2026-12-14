import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type CollectionGrumpi } from '../../services/api';
import { getSession } from '../../services/session';
import GrumpiImage from '../play/GrumpiImage';

export default function PrePlay() {
  const navigate = useNavigate();
  const studentId = getSession()?.studentId;
  const [cards, setCards] = useState<CollectionGrumpi[] | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const startingRef = useRef(false);

  useEffect(() => {
    if (!studentId) return;
    let active = true;
    api.getUserCollection(String(studentId))
      .then(profile => {
        if (active) {
          setCards(profile.grumpis);
          setError('');
        }
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : 'No se pudo cargar la colección.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [studentId, attempt]);

  function toggle(id: number) {
    setSelected(current => current.includes(id) ? current.filter(item => item !== id) : current.length < 3 ? [...current, id] : current);
  }

  async function start() {
    if (!studentId || selected.length !== 3 || startingRef.current) return;
    startingRef.current = true;
    setStarting(true);
    setError('');
    try {
      const battle = await api.startBattle(studentId, selected);
      navigate(`/play/${encodeURIComponent(battle.battle_id)}`, { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'No se pudo iniciar el combate.');
      startingRef.current = false;
      setStarting(false);
    }
  }

  return <main className="min-h-screen bg-slate-950 px-5 py-10 text-white">
    <div className="mx-auto max-w-5xl">
      <button onClick={() => navigate('/')} className="mb-6 min-h-11 text-sm font-bold text-slate-300 hover:text-white">← Volver al menú</button>
      <h1 className="text-4xl font-black italic uppercase tracking-tight text-orange-500">Preparar combate</h1>
      {loading ? <p role="status" className="mt-8 text-slate-300">Cargando tu colección...</p> : !cards ? <>
        <p role="alert" className="mt-6 text-red-300">{error || 'No se pudo cargar la colección.'}</p>
        <button onClick={() => { setLoading(true); setError(''); setAttempt(value => value + 1); }} className="mt-6 rounded-xl bg-orange-600 px-6 py-3 font-bold">Reintentar</button>
      </> : cards.length < 3 ? <div className="mt-8 rounded-3xl border-2 border-orange-900 bg-slate-900 p-6">
        <p role="status" className="text-xl font-bold">Tienes {cards.length}/3 Grumpis necesarios para combatir</p>
        <p className="mt-3 text-slate-300">Necesitas al menos tres Grumpis en tu colección para entrar en la arena.</p>
        <button onClick={() => navigate('/')} className="mt-6 rounded-xl bg-orange-600 px-6 py-3 font-bold">Volver al menú</button>
      </div> : <>
        <p className="mt-3 text-slate-300">Elige 3 Grumpis. El primero será tu líder. Seleccionados: {selected.length}/3</p>
        {error && <p role="alert" className="mt-4 rounded-xl bg-red-950 p-4 text-red-200">{error}</p>}
        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {cards.map(card => {
            const position = selected.indexOf(card.id);
            return <button key={card.id} type="button" aria-pressed={position >= 0} onClick={() => toggle(card.id)}
              className={`overflow-hidden rounded-2xl border-2 bg-slate-900 text-left ${position >= 0 ? 'border-orange-500' : 'border-slate-700'}`}>
              <div className="h-40 bg-slate-800"><GrumpiImage src={card.img_general} name={card.nombre} /></div>
              <div className="p-3">
                <p className="font-black text-white">{card.nombre}</p>
                <p className="text-sm text-orange-400">{card.tipo} · {card.clase}</p>
                <p className="text-sm text-emerald-400">PS {card.ps}</p>
                <p className="mt-2 text-xs text-slate-300">{position >= 0 ? `Seleccionado ${position + 1}${position === 0 ? ' · Líder' : ''}` : 'Seleccionar'}</p>
              </div>
            </button>;
          })}
        </div>
        <button onClick={start} disabled={selected.length !== 3 || starting} className="mt-8 w-full rounded-2xl bg-orange-600 px-6 py-4 text-lg font-black disabled:opacity-50 sm:w-auto">
          {starting ? 'Preparando arena...' : 'Entrar a la arena ⚔️'}
        </button>
      </>}
    </div>
  </main>;
}
