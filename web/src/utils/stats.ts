import type { Stat, Stats } from '../types/game';

/** The six abilities, in the canonical display order. */
export const STATS: readonly Stat[] = [
  'strength',
  'dexterity',
  'constitution',
  'intelligence',
  'wisdom',
  'charisma',
];

const STAT_LABELS: Record<Stat, string> = {
  strength: 'Strength',
  dexterity: 'Dexterity',
  constitution: 'Constitution',
  intelligence: 'Intelligence',
  wisdom: 'Wisdom',
  charisma: 'Charisma',
};

const STAT_DESCRIPTIONS: Record<Stat, string> = {
  strength: 'Raw power and force',
  dexterity: 'Speed, balance, and finesse',
  constitution: 'Endurance and resilience',
  intelligence: 'Reasoning and memory',
  wisdom: 'Perception and intuition',
  charisma: 'Presence and persuasion',
};

/** Human-readable ability name, for example `Dexterity`. */
export const statLabel = (stat: Stat): string => STAT_LABELS[stat];

/** One-line explanation of what the ability covers. */
export const statDescription = (stat: Stat): string => STAT_DESCRIPTIONS[stat];

/**
 * D&D-style ability modifier, mirroring the backend for the 8-16 range.
 *
 * `Math.floor` matches Python's `//` for negative results.
 */
export const statModifier = (value: number): number => Math.floor((value - 10) / 2);

/**
 * Read a stat block with the six abilities in canonical order.
 *
 * Missing or unreadable scores fall back to a neutral 10 so a partial payload
 * never crashes the screen.
 */
export const readStats = (stats: Stats): { stat: Stat; value: number }[] =>
  STATS.map((stat) => ({
    stat,
    value: Number.isFinite(stats[stat]) ? stats[stat] : 10,
  }));
