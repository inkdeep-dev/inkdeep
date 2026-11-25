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
 * It is set as a small editorial label rather than a coloured pill, so it sits
 * inside the same type system as the eyebrows around it. The visible text names
 * the rarity, so the badge stays readable without relying on colour, and the
 * prefixed screen-reader text says what it marks.
 */
export const RarityBadge: React.FC<RarityBadgeProps> = ({
  rarity,
  label = 'Encounter',
  className = '',
}) => (
  <span
    data-rarity={rarity}
    className={`inline-flex items-center rounded-sm border px-2 py-0.5 text-[10px] font-medium uppercase tracking-[0.18em] leading-tight ${rarityClasses(rarity)} ${className}`.trim()}
  >
    <span className="sr-only">{label} rarity: </span>
    {rarityLabel(rarity)}
  </span>
);
