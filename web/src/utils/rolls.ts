import type { RollResult } from '../types/game';

/** Short label for a roll, naming natural 1s and 20s explicitly. */
export const rollVerdict = (roll: RollResult): string => {
  if (roll.die === 20) return 'Critical success';
  if (roll.die === 1) return 'Critical failure';
  return roll.success ? 'Success' : 'Setback';
};

/** Render a modifier with an explicit sign, using a typographic minus. */
export const formatModifier = (value: number): string =>
  `${value < 0 ? '−' : '+'}${Math.abs(value)}`;
