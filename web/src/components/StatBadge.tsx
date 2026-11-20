import React from 'react';
import type { Stat } from '../types/game';
import { statLabel } from '../utils/stats';

interface StatBadgeProps {
  stat: Stat;
  className?: string;
}

/**
 * Small chip naming the ability a suggested action tests.
 *
 * The visible text names the ability, so the check is readable without
 * relying on colour or abbreviation. The screen-reader prefix explains what
 * the chip means without repeating the action label.
 */
export const StatBadge: React.FC<StatBadgeProps> = ({ stat, className = '' }) => (
  <span
    data-stat={stat}
    className={`inline-flex items-center rounded-full border border-current px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${className}`.trim()}
  >
    <span className="sr-only">Checks with </span>
    {statLabel(stat)}
  </span>
);
