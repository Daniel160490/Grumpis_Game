import { clearSession, getSession } from './session';

const API_URL = (import.meta.env.VITE_API_URL?.trim() || 'https://grumpis-game-backend.vercel.app').replace(/\/+$/, '');

export interface CollectionGrumpi {
    id: number;
    nombre: string;
    ps: number;
    tipo: string;
    clase: string;
    img_general: string | null;
}

export interface BattleAttack {
    nombre: string;
    tipo: string;
    damage: number;
    dano: number;
    efecto: string;
}

export interface BattleEvent {
    side: 'player' | 'opponent';
    target: 'player' | 'opponent' | null;
    kind: 'attack' | 'burn' | 'paralysis' | 'switch';
    attack: string;
    damage: number;
    detail: string;
    effectiveness: 'neutral' | 'super_effective' | 'not_very_effective';
    critical: boolean;
    actor_index: number | null;
    target_index: number | null;
}

export interface BattleGrumpi extends CollectionGrumpi {
    hp: number;
    ataques: BattleAttack[] | null;
}

export interface Battle {
    battle_id: string;
    version: number;
    status: 'active' | 'win' | 'loss';
    player: BattleGrumpi[];
    opponent: BattleGrumpi[];
    player_active: number;
    opponent_active: number;
    last_turn: BattleEvent[];
    requires_switch: boolean;
}

export interface GameProfile {
    student_id: number;
    name: string;
    total_steps: number;
    xp: number;
    level: number;
    battles_won: number;
    battles_lost: number;
    favorite_grumpi_id: number | null;
    last_pack_opened_at: string | null;
    unlocked_grumpis: number[];
    grumpis: CollectionGrumpi[];
}

export interface AuthResponse extends GameProfile {
    access_token: string;
    token_type: 'Bearer';
    expires_in: number;
}

export interface PackResponse extends GameProfile {
    opened_grumpi_id: number;
}

export interface LeaderboardEntry {
    username: string;
    level: number;
    battles_won: number;
}

export class ApiError extends Error {
    readonly status: number;
    constructor(message: string, status: number) {
        super(message);
        this.status = status;
    }
}

async function request<T>(path: string, options: RequestInit = {}, authenticated = false): Promise<T> {
    const headers = new Headers(options.headers);
    if (options.body) headers.set('Content-Type', 'application/json');
    let token: string | undefined;
    if (authenticated) {
        const session = getSession();
        if (!session) {
            clearSession();
            throw new ApiError('Tu sesión ha caducado. Vuelve a entrar.', 401);
        }
        token = session.token;
        headers.set('Authorization', `Bearer ${token}`);
    }
    let response: Response;
    try {
        response = await fetch(`${API_URL}${path}`, { ...options, headers });
    } catch {
        throw new Error('No se pudo conectar con el servidor. Comprueba tu conexión.');
    }
    if (!response.ok) {
        if (authenticated && response.status === 401 && getSession()?.token === token) clearSession();
        let detail = '';
        try {
            const body: unknown = await response.json();
            if (typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string') detail = body.detail;
        } catch {
            // Some server errors have no JSON body.
        }
        throw new ApiError(detail || 'No se pudo completar la petición. Inténtalo de nuevo.', response.status);
    }
    return response.json() as Promise<T>;
}

export const api = {
    register: (username: string, password: string) => request<{ username: string; unlocked_grumpis: number[] }>('/register', {
        method: 'POST', body: JSON.stringify({ username, password }),
    }),
    checkCode: (code: string) => request<{ name: string; status: 'setup_pin' | 'require_pin' }>('/auth/check-code', {
        method: 'POST', body: JSON.stringify({ code }),
    }),
    setupPin: (code: string, pin: string) => request<AuthResponse>('/auth/setup-pin', {
        method: 'POST', body: JSON.stringify({ code, pin }),
    }),
    loginPin: (code: string, pin: string) => request<AuthResponse>('/auth/login-pin', {
        method: 'POST', body: JSON.stringify({ code, pin }),
    }),
    getUserCollection: (studentId: string) => request<GameProfile>(`/user/collection/${encodeURIComponent(studentId)}`, {}, true),
    startBattle: (studentId: number, grumpiIds: number[]) => request<Battle>('/battle/start', {
        method: 'POST', body: JSON.stringify({ student_id: studentId, grumpi_ids: grumpiIds }),
    }, true),
    getBattle: (battleId: string) => request<Battle>(`/battle/${encodeURIComponent(battleId)}`, {}, true),
    battleTurn: (battleId: string, version: number, attackIndex: number) => request<Battle>(`/battle/${encodeURIComponent(battleId)}/turn`, {
        method: 'POST', body: JSON.stringify({ version, attack_index: attackIndex }),
    }, true),
    switchGrumpi: (battleId: string, version: number, targetIndex: number) => request<Battle>(`/battle/${encodeURIComponent(battleId)}/turn`, {
        method: 'POST', body: JSON.stringify({ version, action: 'switch', target_index: targetIndex }),
    }, true),
    getLeaderboard: () => request<LeaderboardEntry[]>('/leaderboard'),
    updateFavorite: (studentId: string, grumpi_id: number) => request<{ status: 'updated'; favorite_id: number }>('/user/favorite', {
        method: 'POST', body: JSON.stringify({ student_id: Number(studentId), grumpi_id }),
    }, true),
    openPack: (studentId: string) => request<PackResponse>('/user/add-grumpi', {
        method: 'POST', body: JSON.stringify({ student_id: Number(studentId) }),
    }, true),
    updateSteps: (studentId: number, sourceId: string, totalSteps: number) => request<{
        status: 'updated'; total_steps: number; xp: number; level: number;
        accepted_total: number; pack_available_at: string | null; pack_ready: boolean;
        pack_wait_seconds: number; xp_to_next_level: number;
    }>('/user/update-steps', {
        method: 'PATCH', body: JSON.stringify({ student_id: studentId, source_id: sourceId, total_steps: totalSteps }),
    }, true),
    updateBattleStats: (studentId: string, result: 'win' | 'loss') => request<{ status: 'updated'; new_level: number }>(
        `/update-battle-stats/${encodeURIComponent(studentId)}?result=${result}`, { method: 'POST' }, true,
    ),
};
