import type { GameState, RecentRun } from '../types/game';

const RECENT_RUNS_KEY = 'inkdeep.recentRuns';
const MAX_RECENT_RUNS = 5;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function getLocalStorage(): Storage | null {
  try {
    return typeof window === 'undefined' ? null : window.localStorage;
  } catch {
    // Private or restricted contexts can deny storage access.
    return null;
  }
}

function isRecentRun(value: unknown): value is RecentRun {
  if (typeof value !== 'object' || value === null) return false;
  const run = value as Partial<RecentRun>;
  return (
    typeof run.uuid === 'string' &&
    UUID_PATTERN.test(run.uuid) &&
    typeof run.heroName === 'string' &&
    run.heroName.trim().length > 0 &&
    (run.mode === 'fantasy' || run.mode === 'fun') &&
    typeof run.currentFloor === 'number' &&
    Number.isFinite(run.currentFloor) &&
    typeof run.maxFloors === 'number' &&
    Number.isFinite(run.maxFloors) &&
    typeof run.updatedAt === 'number' &&
    Number.isFinite(run.updatedAt)
  );
}

/** Read the local recent-runs list, dropping corrupt or invalid entries. */
export function readRecentRuns(): RecentRun[] {
  try {
    const raw = getLocalStorage()?.getItem(RECENT_RUNS_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(isRecentRun)
      .sort((left, right) => right.updatedAt - left.updatedAt)
      .slice(0, MAX_RECENT_RUNS);
  } catch {
    return [];
  }
}

/** Persist the list; storage failures are best-effort and never block play. */
export function writeRecentRuns(runs: RecentRun[]): boolean {
  const storage = getLocalStorage();
  if (!storage) return false;
  try {
    storage.setItem(RECENT_RUNS_KEY, JSON.stringify(runs));
    return true;
  } catch {
    // Storage is optional; the current session still works without it.
    return false;
  }
}

/**
 * Add or refresh one run in the capped recent list.
 *
 * Multiple tabs share localStorage with a last-write-wins rule: the latest
 * save wins and the list stays ordered by its timestamp.
 */
export function rememberRun(state: GameState): RecentRun[] {
  const run: RecentRun = {
    uuid: state.uuid,
    heroName: state.heroName,
    mode: state.mode,
    currentFloor: state.currentFloor,
    maxFloors: state.maxFloors,
    updatedAt: Date.now(),
  };
  if (!isRecentRun(run)) return readRecentRuns();
  const previous = readRecentRuns();
  const next = [
    run,
    ...previous.filter((entry) => entry.uuid !== run.uuid),
  ].slice(0, MAX_RECENT_RUNS);
  return writeRecentRuns(next) ? next : previous;
}

export function removeRecentRun(uuid: string): RecentRun[] {
  const next = readRecentRuns().filter((entry) => entry.uuid !== uuid);
  writeRecentRuns(next);
  return next;
}

/** Type guard used by callers deciding whether to call the resume route. */
export function isValidRunId(uuid: string): boolean {
  return UUID_PATTERN.test(uuid);
}
