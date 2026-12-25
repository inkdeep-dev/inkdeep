import { Budget, ByokSettings, GameOptions, GameState } from '../types/game';

const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');
const SESSION_STORAGE_KEY = 'inkdeep-session-id';

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter: number | null;
  /** Which limiter produced a 429, when the API reports it. */
  readonly rateLimitScope: string | null;

  constructor(
    message: string,
    status: number,
    retryAfter: number | null = null,
    rateLimitScope: string | null = null
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
    this.rateLimitScope = rateLimitScope;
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

function parseRateLimitScope(response: Response): string | null {
  const raw = response.headers?.get?.('X-Rate-Limit-Scope');
  const scope = raw?.trim().toLowerCase();
  return scope ? scope : null;
}

/**
 * Headers that carry a caller-supplied provider credential. Only sent when the
 * player supplied one; the budget endpoint never receives them.
 */
function byokHeaders(byok?: ByokSettings | null): Record<string, string> {
  const supplied = byok?.supplied.trim();
  if (!byok || !supplied) return {};
  const headers: Record<string, string> = {
    'X-Provider': byok.provider,
    'X-Provider-Key': supplied,
  };
  const model = byok.model.trim();
  if (model) headers['X-Provider-Model'] = model;
  return headers;
}

async function request<T>(
  path: string,
  init?: RequestInit,
  timeoutMs = 120_000,
  byok?: ByokSettings | null
): Promise<T> {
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
        ...byokHeaders(byok),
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
      throw new ApiError(
        detail,
        response.status,
        parseRetryAfter(response),
        parseRateLimitScope(response)
      );
    }

    return await response.json() as T;
  } finally {
    clearTimeout(timer);
  }
}

function post<T>(
  path: string,
  body?: unknown,
  byok?: ByokSettings | null
): Promise<T> {
  return request<T>(
    path,
    {
      method: 'POST',
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    120_000,
    byok
  );
}

export const gameApi = {
  /** Read-only shared budget; safe to poll on mount and after a 429. */
  getBudget(timeoutMs = 5_000): Promise<Budget> {
    return request<Budget>('/api/budget', undefined, timeoutMs);
  },

  createGame(options: GameOptions, byok?: ByokSettings | null): Promise<GameState> {
    return post<GameState>('/api/games', options, byok);
  },

  getGame(
    uuid: string,
    timeoutMs = 120_000,
    byok?: ByokSettings | null
  ): Promise<GameState> {
    return request<GameState>(`/api/games/${uuid}`, undefined, timeoutMs, byok);
  },

  /** @deprecated Hero rerolls are retired; the endpoint always returns 409. */
  rerollCharacters(uuid: string, byok?: ByokSettings | null): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/reroll-characters`, undefined, byok);
  },

  selectCharacter(
    uuid: string,
    index: number,
    optionSetId: string,
    byok?: ByokSettings | null
  ): Promise<GameState> {
    return post<GameState>(
      `/api/games/${uuid}/select-character`,
      { index, optionSetId },
      byok
    );
  },

  makeChoice(
    uuid: string,
    choice: string,
    useFlourish = false,
    byok?: ByokSettings | null
  ): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/choice`, { choice, useFlourish }, byok);
  },

  rerollCheck(uuid: string, byok?: ByokSettings | null): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/reroll-check`, undefined, byok);
  },

  purchaseItem(
    uuid: string,
    itemId: string,
    byok?: ByokSettings | null
  ): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/shop/purchase`, { itemId }, byok);
  },

  useItem(
    uuid: string,
    itemId: string,
    byok?: ByokSettings | null
  ): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/items/use`, { itemId }, byok);
  },

  nextFloor(uuid: string, byok?: ByokSettings | null): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/next-floor`, undefined, byok);
  },
};
