export interface GameSession {
  studentId: number;
  name: string;
  token: string;
  expiresAt: number;
}

const SESSION_KEY = 'grumpi_session';
export const SESSION_EVENT = 'grumpi-session-change';

export function getSession(): GameSession | null {
  const raw = localStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value !== 'object' || value === null) return null;
    const session = value as Partial<GameSession>;
    if (!Number.isSafeInteger(session.studentId) || !session.studentId || session.studentId < 1 || typeof session.name !== 'string' ||
        typeof session.token !== 'string' || !session.token ||
        typeof session.expiresAt !== 'number' || !Number.isFinite(session.expiresAt) ||
        session.expiresAt <= Date.now()) return null;
    return session as GameSession;
  } catch (error) {
    console.warn('La sesión guardada no es válida.', error);
    return null;
  }
}

export function saveSession(session: GameSession) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  localStorage.setItem('grumpi_user', String(session.studentId));
  localStorage.removeItem('grumpi_favorito');
  window.dispatchEvent(new Event(SESSION_EVENT));
}

export function clearSession() {
  localStorage.removeItem(SESSION_KEY);
  localStorage.removeItem('grumpi_user');
  localStorage.removeItem('grumpi_favorito');
  window.dispatchEvent(new Event(SESSION_EVENT));
}
