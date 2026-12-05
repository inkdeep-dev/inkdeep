import { useEffect, useState } from 'react';

import type { Budget } from '../types/game';
import { gameApi } from '../utils/api';

/**
 * Read the shared demo budget. It never spends a model call, so both the
 * landing screen and the provider panel can use it freely. ``refreshKey``
 * refetches after a rate limit without changing the request itself.
 */
export function useSharedBudget(refreshKey?: number | null): Budget | null {
  const [budget, setBudget] = useState<Budget | null>(null);

  useEffect(() => {
    let cancelled = false;
    gameApi
      .getBudget()
      .then((next) => {
        if (!cancelled) setBudget(next);
      })
      .catch(() => {
        // Keep the landing usable when the budget endpoint is down.
        if (!cancelled) setBudget(null);
      });
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  return budget;
}
