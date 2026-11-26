import { useEffect, useRef, useState } from 'react';

export interface ValueDelta {
  /** Signed change since the previous value, or null when nothing changed. */
  delta: number | null;
  /** The value before the latest change. */
  previous: number | undefined;
  /** Increments on each non-zero change so callers can replay animations. */
  pulseKey: number;
}

/**
 * Observe a resource number and report its latest change.
 *
 * The first observed value is treated as the baseline, so restoring a saved
 * game does not animate. The delta clears after the receipt has finished
 * floating, and the caller is responsible for honouring reduced motion.
 */
export function useValueDelta(value: number | undefined): ValueDelta {
  const previous = useRef<number | undefined>(undefined);
  const [feedback, setFeedback] = useState<ValueDelta>({
    delta: null,
    previous: undefined,
    pulseKey: 0,
  });
  const timer = useRef<number | null>(null);

  useEffect(() => {
    if (value === undefined) return;
    if (previous.current === undefined) {
      previous.current = value;
      return;
    }

    const before = previous.current;
    const delta = value - before;
    previous.current = value;
    if (delta === 0) return;

    setFeedback((current) => ({
      delta,
      previous: before,
      pulseKey: current.pulseKey + 1,
    }));
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      setFeedback((current) => ({ ...current, delta: null }));
    }, 950);
  }, [value]);

  useEffect(
    () => () => {
      if (timer.current !== null) window.clearTimeout(timer.current);
    },
    []
  );

  return feedback;
}
