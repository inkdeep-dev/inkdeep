import React from 'react';
import type { Stat } from '../types/game';
import { statLabel } from '../utils/stats';

interface StatBadgeProps {
  stat: Stat;
  className?: string;
}

/**
 * Small label naming the ability a suggested action tests.
 *
 * It reads as secondary metadata beside the action, so it carries no border of
 * its own; the muted-gold tone comes from the screen's theme. The visible text
 * names the ability, so the check is readable without relying on colour. The
 * screen-reader prefix explains what the label means without repeating the
 * action.
 */
export const StatBadge: React.FC<StatBadgeProps> = ({ stat, className = '' }) => (
  <span
    data-stat={stat}
    className={`inline-flex shrink-0 items-center text-[10px] font-medium uppercase tracking-[0.16em] leading-tight ${className}`.trim()}
  >
    <span className="sr-only">Checks with </span>
    {statLabel(stat)}
  </span>
);
