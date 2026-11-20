import { GameOptions, GameState } from '../types/game';

const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');
const SESSION_STORAGE_KEY = 'inkdeep-session-id';

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter: number | null;

  constructor(message: string, status: number, retryAfter: number | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

function createSessionId(): string {
  const uuid = globalThis.crypto?.randomUUID?.();
  if (uuid) return uuid;
  return `session-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function getSessionId(): string | null {
  try {
    if (typeof sessionStorage === 'undefined') return null;
    const existing = sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (existing) return existing;
    const created = createSessionId();
    sessionStorage.setItem(SESSION_STORAGE_KEY, created);
    return created;
  } catch {
    return null;
  }
}

function parseRetryAfter(response: Response): number | null {
  const raw = response.headers?.get?.('Retry-After');
  if (!raw) return null;
  const seconds = Number.parseInt(raw, 10);
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : null;
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 120_000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const sessionId = getSessionId();
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(sessionId ? { 'X-Session-ID': sessionId } : {}),
        ...init?.headers,
      },
    });

    if (!response.ok) {
      let detail = `Request failed with status ${response.status}`;
      try {
        const body = await response.json();
        if (typeof body?.detail === 'string') {
          detail = body.detail;
        }
      } catch {
        // Keep the status-based message when the response is not JSON.
      }
      throw new ApiError(detail, response.status, parseRetryAfter(response));
    }

    return await response.json() as T;
  } finally {
    clearTimeout(timer);
  }
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const gameApi = {
  createGame(options: GameOptions): Promise<GameState> {
    return post<GameState>('/api/games', options);
  },

  getGame(uuid: string, timeoutMs = 120_000): Promise<GameState> {
    return request<GameState>(`/api/games/${uuid}`, undefined, timeoutMs);
  },

  rerollScenarios(uuid: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/reroll-scenarios`);
  },

  rerollCharacters(uuid: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/reroll-characters`);
  },

  selectScenario(uuid: string, index: number, optionSetId: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/select-scenario`, { index, optionSetId });
  },

  selectCharacter(uuid: string, index: number, optionSetId: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/select-character`, { index, optionSetId });
  },

  makeChoice(uuid: string, choice: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/choice`, { choice });
  },

  claimReward(uuid: string, token: string, coins: number): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/reward`, { token, coins });
  },

  purchaseItem(uuid: string, itemId: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/shop/purchase`, { itemId });
  },

  nextFloor(uuid: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/next-floor`);
  },
};
