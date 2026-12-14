import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api, type Battle, type BattleGrumpi } from '../../services/api';
import GrumpiImage from './GrumpiImage';

function Fighter({ card, label }: { card: BattleGrumpi | undefined; label: string }) {
  if (!card) return <div className="rounded-2xl bg-slate-900 p-5 text-slate-400">{label}: equipo derrotado</div>;
  return <section className="rounded-2xl border-2 border-slate-700 bg-slate-900 p-4">
    <p className="text-xs font-bold uppercase tracking-widest text-orange-400">{label}</p>
    <div className="mx-auto mt-3 h-40 max-w-48 overflow-hidden rounded-xl bg-slate-800"><GrumpiImage src={card.img_general} name={card.nombre} /></div>
    <h2 className="mt-3 text-xl font-black">{card.nombre}</h2>
    <p className="text-sm text-slate-300">{card.tipo} · {card.clase}</p>
    <p className="mt-2 font-bold text-emerald-400">PS {card.hp} / {card.ps}</p>
    <progress className="w-full accent-emerald-500" aria-label={`PS de ${card.nombre}`} max={card.ps} value={card.hp} />
  </section>;
}

export default function Play() {
  const { battleId = '' } = useParams();
  const navigate = useNavigate();
  const [battle, setBattle] = useState<Battle | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const sendingRef = useRef(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      setBattle(await api.getBattle(battleId));
      setError('');
      setNeedsRefresh(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'No se pudo recuperar el combate.');
      setNeedsRefresh(true);
    } finally {
      setLoading(false);
    }
  }, [battleId]);

  useEffect(() => {
    let active = true;
    api.getBattle(battleId)
      .then(data => { if (active) setBattle(data); })
      .catch((reason: unknown) => {
        if (active) {
          setError(reason instanceof Error ? reason.message : 'No se pudo cargar el combate.');
          setNeedsRefresh(true);
        }
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [battleId]);

  async function attack(index: number) {
    if (!battle || sendingRef.current || needsRefresh) return;
    sendingRef.current = true;
    setSending(true);
    setError('');
    try {
      setBattle(await api.battleTurn(battleId, battle.version, index));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'No se pudo enviar el ataque.');
      setNeedsRefresh(true);
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  const player = battle?.player[battle.player_active];
  const opponent = battle?.opponent[battle.opponent_active];
  return <main className="min-h-screen bg-slate-950 px-5 py-8 text-white">
    <div className="mx-auto max-w-3xl">
      <h1 className="text-4xl font-black italic uppercase text-orange-500">Arena Grumpi</h1>
      {loading && <p role="status" className="mt-5 text-slate-300">Cargando combate...</p>}
      {error && <div role="alert" className="mt-5 rounded-xl bg-red-950 p-4 text-red-200">
        <p>{error}</p>
        {needsRefresh && <button onClick={refresh} disabled={loading} className="mt-3 rounded-lg bg-orange-600 px-4 py-2 font-bold text-white disabled:opacity-50">Recuperar combate</button>}
      </div>}
      {battle && <>
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <Fighter card={player} label="Tu Grumpi" />
          <Fighter card={opponent} label="Rival" />
        </div>
        <p className="mt-4 text-sm text-slate-400">Tu equipo: {battle.player.filter(card => card.hp > 0).length}/3 · Rival: {battle.opponent.filter(card => card.hp > 0).length}/3</p>
        {battle.last_turn.length > 0 && <div aria-live="polite" className="mt-4 rounded-xl bg-slate-900 p-4 text-sm text-slate-200">
          {battle.last_turn.map((event, index) => <p key={index}>{event.side === 'player' ? 'Tu Grumpi' : 'El rival'} usó {event.attack}: {event.damage} de daño.</p>)}
        </div>}
        {battle.status === 'active' ? <section className="mt-6">
          <h2 className="text-xl font-black">Elige un ataque</h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {(player?.ataques ?? []).map((attackItem, index) => <button key={index} onClick={() => attack(index)} disabled={sending || loading || needsRefresh}
              className="min-h-16 rounded-xl border-2 border-orange-700 bg-slate-900 px-4 py-3 text-left disabled:opacity-50">
              <span className="block font-bold">{attackItem.nombre}</span>
              <span className="text-sm text-slate-300">{attackItem.tipo} · {attackItem.damage} de daño base</span>
            </button>)}
          </div>
          {!player?.ataques?.length && <p role="alert" className="mt-3 text-orange-300">No hay ataques disponibles. Recupera el combate o vuelve al menú.</p>}
          {sending && <p role="status" className="mt-3 text-slate-300">Resolviendo turno...</p>}
        </section> : <section aria-live="polite" className="mt-6 rounded-2xl border-2 border-orange-700 bg-slate-900 p-5">
          <h2 className="text-2xl font-black text-orange-400">{battle.status === 'win' ? '¡Victoria!' : 'Combate terminado'}</h2>
          <p className="mt-2 text-slate-300">El resultado y la XP se han registrado en tu perfil.</p>
          <button onClick={() => navigate('/profile')} className="mt-4 rounded-xl bg-orange-600 px-5 py-3 font-bold">Ver mi perfil</button>
        </section>}
      </>}
      <button onClick={() => navigate('/')} className="mt-8 min-h-11 text-sm font-bold text-slate-300 hover:text-white">Volver al menú</button>
    </div>
  </main>;
}
