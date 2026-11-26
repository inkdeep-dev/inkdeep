/**
 * Flair thresholds mirrored from the API.
 *
 * The server owns the score and sends the run's final `epilogueTitle`. The live
 * meter still needs the same tiers so the title updates as the run unfolds.
 * Keep this list in step with `FLAIR_TITLES` in `api/game/core.py`.
 */
const FLAIR_TITLES: readonly (readonly [number, string])[] = [
  [24, 'The Unbound Improviser'],
  [12, 'The Flourishing Hero'],
  [6, 'The Quick-Witted'],
];

/** The legend title a run has earned at the given Flair. */
export const flairTitle = (flair: number): string => {
  for (const [threshold, title] of FLAIR_TITLES) {
    if (flair >= threshold) return title;
  }
  return 'The Steady Hand';
};

/**
 * Flair still needed for the next Flourish charge, or null when every charge is
 * already held or the next threshold is beyond the run cap. The score keeps
 * climbing after the last charge, so a full meter simply reports the cap.
 */
export const flairToNextFlourish = (
  flair: number,
  flairPerFlourish: number,
  flourishes: number,
  maxFlourishes: number,
  maxFlair = Number.POSITIVE_INFINITY
): number | null => {
  if (flourishes >= maxFlourishes) return null;
  if (flairPerFlourish <= 0) return null;
  const nextThreshold = (Math.floor(flair / flairPerFlourish) + 1) * flairPerFlourish;
  if (nextThreshold > maxFlair) return null;
  return nextThreshold - flair;
};
