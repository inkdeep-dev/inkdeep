import React from 'react';
import type { Rarity } from '../types/game';
import { rarityClasses, rarityLabel } from '../utils/rarity';

interface RarityBadgeProps {
  rarity: Rarity;
  /** Optional label prefix, for example `Encounter` or `Item`. */
  label?: string;
  className?: string;
}

/**
 * Rarity tag for encounters and loot.
 *
 * The visible text names the rarity, so the badge stays readable without
 * relying on colour, and the prefixed screen-reader text says what it marks.
 */
export const RarityBadge: React.FC<RarityBadgeProps> = ({
  rarity,
  label = 'Encounter',
  className = '',
}) => (
  <span
    data-rarity={rarity}
    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide ${rarityClasses(rarity)} ${className}`.trim()}
  >
    <span className="sr-only">{label} rarity: </span>
    {rarityLabel(rarity)}
  </span>
);
