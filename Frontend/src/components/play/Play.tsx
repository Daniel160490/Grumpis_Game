import { useCallback, useEffect, useRef, useState, type CSSProperties } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api, type Battle, type BattleEvent, type BattleGrumpi } from '../../services/api';
import GrumpiImage from './GrumpiImage';
import './Play.css';

type Side = 'player' | 'opponent';

const typeColors: Record<string, string> = {
  fuego: '#ff6a32', agua: '#4ca9ff', vida: '#77d986', tierra: '#dca15b',
  rayo: '#ffe266', luz: '#fff2a1', oscuridad: '#b28cff', normal: '#c4cbd7',
};

function describeEvent(event: BattleEvent): string {
  if (event.kind === 'switch' || event.kind === 'burn' || event.kind === 'paralysis') return event.detail;
  const subject = event.side === 'player' ? 'Tu Grumpi' : 'El rival';
  const effectiveness = event.damage > 0 && event.effectiveness === 'super_effective' ? ' ¡Muy eficaz!' :
    event.damage > 0 && event.effectiveness === 'not_very_effective' ? ' Poco eficaz.' : '';
  return `${subject} usó ${event.attack}${event.damage > 0 ? ` e hizo ${event.damage} de daño` : ''}.${effectiveness}${event.critical ? ' ¡Crítico!' : ''}${event.detail ? ` ${event.detail}` : ''}`;
}

function DialogueText({ message }: { message: string }) {
  const characters = Array.from(message);
  const [visible, setVisible] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches ? characters.length : 0);

  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    let count = 0;
    const timer = window.setInterval(() => {
      count = Math.min(characters.length, count + Math.max(1, Math.ceil(characters.length / 45)));
      setVisible(count);
      if (count === characters.length) window.clearInterval(timer);
    }, 14);
    return () => window.clearInterval(timer);
  }, [message, characters.length]);

  return <p><span aria-hidden="true">{characters.slice(0, visible).join('')}</span><span className="sr-only" aria-live="polite">{message}</span></p>;
}

function HealthHud({ card, side }: { card: BattleGrumpi | undefined; side: Side }) {
  if (!card) return <div className="battle-hud battle-hud-empty">Equipo derrotado</div>;
  const percent = card.ps > 0 ? Math.max(0, Math.min(100, card.hp / card.ps * 100)) : 0;
  const healthColor = percent > 50 ? 'healthy' : percent >= 20 ? 'warning' : 'danger';
  return <section className="battle-hud" aria-label={`${side === 'player' ? 'Tu Grumpi' : 'Rival'}: ${card.nombre}`}>
    <div className="battle-hud-top"><span>{side === 'player' ? 'TU GRUMPI' : 'RIVAL'}</span><span className="battle-hud-dot" /></div>
    <h2>{card.nombre}</h2>
    <p className="battle-hud-type">{card.tipo} <span> / </span> {card.clase}</p>
    <div className="battle-health-label"><span>PS</span><strong>{card.hp} <small>/ {card.ps}</small></strong></div>
    <div role="progressbar" aria-label={`PS de ${card.nombre}`} aria-valuemin={0} aria-valuemax={card.ps} aria-valuenow={card.hp} className="battle-health-track">
      <div className={`battle-health-fill ${healthColor}`} style={{ width: `${percent}%` }} />
    </div>
  </section>;
}

function TeamOrbs({ team, active, side, disabled, onSwitch }: {
  team: BattleGrumpi[]; active: number; side: Side; disabled: boolean; onSwitch: (index: number) => void;
}) {
  return <div className={`battle-orbs battle-orbs-${side}`} aria-label={side === 'player' ? 'Tu equipo' : 'Equipo rival'}>
    {team.map((card, index) => {
      const state = card.hp <= 0 ? 'defeated' : index === active ? 'active' : 'ready';
      const label = `${card.nombre}: ${state === 'defeated' ? 'derrotado' : state === 'active' ? 'activo' : `${card.hp} PS`}`;
      return side === 'player'
        ? <button key={index} type="button" className={`battle-orb ${state}`} aria-label={label}
          aria-current={state === 'active' ? 'true' : undefined} disabled={disabled || state !== 'ready'}
          onClick={() => onSwitch(index)} title={label}><span /></button>
        : <span key={index} className={`battle-orb ${state}`} aria-label={label} role="img"><span /></span>;
    })}
  </div>;
}

function Card({ card, side, event, leaving }: { card: BattleGrumpi | undefined; side: Side; event: BattleEvent | null; leaving: boolean }) {
  const isAttacking = event?.kind === 'attack' && event.side === side;
  const target = event?.target ?? (event?.side === 'player' ? 'opponent' : 'player');
  const isHit = event && event.damage > 0 && target === side;
  const color = typeColors[card?.tipo.toLowerCase() ?? ''] ?? typeColors.normal;
  return <div className="battle-card-column">
    <div key={`${side}-${card?.id ?? 'empty'}`} className={`battle-card-entry ${leaving ? 'battle-card-leave' : ''}`}>
      <div className={`battle-card battle-card-${side} ${isAttacking ? 'is-attacking' : ''} ${isHit ? 'is-hit' : ''}`}
        style={{ '--element-color': color } as CSSProperties}>
        {card ? <GrumpiImage src={card.img_general} name={card.nombre} /> : <div className="battle-empty-card">Sin Grumpis</div>}
      </div>
      {isHit && <div key={`${event.attack}-${event.damage}`} className="battle-damage" aria-hidden="true">
        {event.critical && <span>¡Crítico!</span>}
        {event.effectiveness === 'super_effective' && <span>¡Muy eficaz!</span>}
        <strong>-{event.damage} PS</strong>
      </div>}
    </div>
  </div>;
}

export default function Play() {
  const { battleId = '' } = useParams();
  const navigate = useNavigate();
  const [battle, setBattle] = useState<Battle | null>(null);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const [event, setEvent] = useState<BattleEvent | null>(null);
  const [leaving, setLeaving] = useState<Side | null>(null);
  const sendingRef = useRef(false);
  const mounted = useRef(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getBattle(battleId);
      if (mounted.current) {
        setBattle(data);
        setError('');
        setNeedsRefresh(false);
      }
    } catch (reason) {
      if (mounted.current) {
        setError(reason instanceof Error ? reason.message : 'No se pudo recuperar el combate.');
        setNeedsRefresh(true);
      }
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, [battleId]);

  useEffect(() => {
    mounted.current = true;
    void refresh();
    return () => { mounted.current = false; };
  }, [refresh]);

  async function act(action: 'attack' | 'switch', index: number) {
    if (!battle || sendingRef.current || needsRefresh || loading) return;
    sendingRef.current = true;
    setSending(true);
    setError('');
    try {
      const result = action === 'attack'
        ? await api.battleTurn(battleId, battle.version, index)
        : await api.switchGrumpi(battleId, battle.version, index);
      if (!mounted.current) return;
      let visual = { ...battle, player: battle.player.map(card => ({ ...card })), opponent: battle.opponent.map(card => ({ ...card })) };
      for (const turnEvent of result.last_turn) {
        const actorIndex = turnEvent.actor_index;
        const actorKey = turnEvent.side === 'player' ? 'player_active' : 'opponent_active';
        if (actorIndex != null && visual[actorKey] !== actorIndex) {
          setLeaving(turnEvent.side);
          await new Promise(resolve => setTimeout(resolve, 180));
          if (!mounted.current) return;
          visual = { ...visual, [actorKey]: actorIndex };
          setBattle(visual);
          setLeaving(null);
        }
        setEvent(turnEvent);
        await new Promise(resolve => setTimeout(resolve, 650));
        if (!mounted.current) return;
        const target = turnEvent.target;
        const targetIndex = turnEvent.target_index;
        if (target && targetIndex != null && visual[target][targetIndex] && turnEvent.damage > 0) {
          const team = visual[target].map((card, cardIndex) => cardIndex === targetIndex
            ? { ...card, hp: Math.max(0, card.hp - turnEvent.damage) } : card);
          visual = { ...visual, [target]: team };
          setBattle(visual);
        }
      }
      setEvent(null);
      const changedSide: Side | null = result.player_active !== visual.player_active ? 'player' :
        result.opponent_active !== visual.opponent_active ? 'opponent' : null;
      if (changedSide) {
        setLeaving(changedSide);
        await new Promise(resolve => setTimeout(resolve, 180));
        if (!mounted.current) return;
      }
      setBattle(result);
      setLeaving(null);
    } catch (reason) {
      if (mounted.current) {
        setError(reason instanceof Error ? reason.message : 'No se pudo enviar la acción.');
        setNeedsRefresh(true);
      }
    } finally {
      sendingRef.current = false;
      if (mounted.current) setSending(false);
    }
  }

  const player = battle?.player[battle.player_active];
  const opponent = battle?.opponent[battle.opponent_active];
  const requiresSwitch = Boolean(battle?.requires_switch);
  const locked = sending || loading || needsRefresh || battle?.status !== 'active';
  const lastMessage = battle?.last_turn.map(describeEvent).join(' ');
  const message = event ? describeEvent(event) : requiresSwitch ? '¡Tu Grumpi ha sido derrotado! Elige otro orbe para continuar.' :
    lastMessage || '¡La arena está lista! Elige un ataque para comenzar.';

  return <main className="battle-screen">
    <div className="battle-shell">
      <header className="battle-header">
        <button className="battle-back" onClick={() => navigate('/')} aria-label="Volver al menú">← <span>MENÚ</span></button>
        <div><p>GRUMPI NETWORK <span> / </span> COMBATE</p><h1>ARENA <em>GRUMPI</em></h1></div>
        <span className="battle-live"><i /> EN VIVO</span>
      </header>
      {loading && <p role="status" className="battle-notice">Cargando combate...</p>}
      {error && <div role="alert" className="battle-error"><p>{error}</p>
        {needsRefresh && <button onClick={refresh} disabled={loading}>Recuperar combate</button>}
      </div>}
      {battle && <>
        <div className="battle-field">
          <div className="battle-field-grid" aria-hidden="true" />
          <div className="battle-row battle-row-opponent">
            <div className="battle-combatant">
              <Card card={opponent} side="opponent" event={event} leaving={leaving === 'opponent'} />
              <TeamOrbs team={battle.opponent} active={battle.opponent_active} side="opponent" disabled onSwitch={() => {}} />
            </div>
            <HealthHud card={opponent} side="opponent" />
          </div>
          <div className="battle-midline" aria-hidden="true"><span /> <strong>VS</strong> <span /></div>
          <div className="battle-row battle-row-player">
            <HealthHud card={player} side="player" />
            <div className="battle-combatant">
              <Card card={player} side="player" event={event} leaving={leaving === 'player'} />
              <TeamOrbs team={battle.player} active={battle.player_active} side="player" disabled={locked} onSwitch={index => void act('switch', index)} />
            </div>
          </div>
        </div>
        <section className="battle-console">
          <div className="battle-dialogue">
            <div className="battle-dialogue-title"><span>◈</span> COMUNICADO DE COMBATE <i /></div>
            <DialogueText key={message} message={message} />
          </div>
          {battle.status === 'active' ? <div className="battle-actions">
            <div className="battle-actions-heading"><h2>ELIGE TU MOVIMIENTO</h2><span>{requiresSwitch ? 'CAMBIO OBLIGATORIO' : 'TU TURNO'}</span></div>
            {requiresSwitch && <p className="battle-switch-hint">Pulsa un orbe iluminado de tu equipo. El cambio es gratuito.</p>}
            <div className="battle-attack-grid">
              {(player?.ataques ?? []).map((attack, index) => <button key={index} className="battle-attack" onClick={() => void act('attack', index)} disabled={locked || requiresSwitch}>
                <span className="battle-attack-number">0{index + 1} <i>↗</i></span>
                <span className="battle-attack-name">{attack.nombre}</span>
                <span className="battle-attack-meta"><b>{attack.tipo}</b><strong>{attack.damage} <small>DAÑO</small></strong></span>
                <span className="battle-attack-effect">{attack.efecto?.trim() || 'Sin efecto adicional'}</span>
              </button>)}
            </div>
            {!player?.ataques?.length && !requiresSwitch && <p role="alert" className="battle-switch-hint">No hay ataques disponibles. Recupera el combate o vuelve al menú.</p>}
            {sending && <p role="status" className="battle-switch-hint">Resolviendo acción...</p>}
            {!requiresSwitch && <p className="battle-orb-hint">Pulsa un orbe disponible para cambiar de Grumpi. Consume tu turno.</p>}
          </div> : <div className="battle-result" aria-live="polite">
            <h2>{battle.status === 'win' ? '¡VICTORIA!' : 'COMBATE TERMINADO'}</h2>
            <p>El resultado y la XP se han registrado en tu perfil.</p>
            <button onClick={() => navigate('/profile')}>Ver mi perfil →</button>
          </div>}
        </section>
      </>}
    </div>
  </main>;
}
