import { useEffect, useState } from 'react';

import type { Budget } from '../types/game';
import { gameApi } from '../utils/api';

/**
 * A budget read that keeps loading apart from failure.
 *
 * The landing status has a different line for each: a failed request must not
 * look like a budget of zero, and a slow one must not look like a failed one.
 */
export type SharedBudgetRead =
  | { status: 'loading' | 'failed'; budget: null }
  | { status: 'ready'; budget: Budget };

/**
 * Read the shared demo budget. It never spends a model call, so both the
 * landing screen and the provider panel can use it freely. ``refreshKey``
 * refetches after a rate limit without changing the request itself.
 */
export function useSharedBudget(refreshKey?: number | null): SharedBudgetRead {
  const [read, setRead] = useState<SharedBudgetRead>({
    status: 'loading',
    budget: null,
  });

  useEffect(() => {
    let cancelled = false;
    gameApi
      .getBudget()
      .then((next) => {
        if (!cancelled) setRead({ status: 'ready', budget: next });
      })
      .catch(() => {
        // Keep the landing usable when the budget endpoint is down.
        if (!cancelled) setRead({ status: 'failed', budget: null });
      });
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  return read;
}
