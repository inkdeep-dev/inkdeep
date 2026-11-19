import { GameOptions, GameState } from '../types/game';

const API_BASE = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '');

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit, timeoutMs = 120_000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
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
      throw new ApiError(detail, response.status);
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

  nextFloor(uuid: string): Promise<GameState> {
    return post<GameState>(`/api/games/${uuid}/next-floor`);
  },
};
