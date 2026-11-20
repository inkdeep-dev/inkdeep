import React from 'react';
import type { Stats } from '../types/game';
import { readStats, statDescription, statLabel, statModifier } from '../utils/stats';
import { formatModifier } from '../utils/rolls';

interface StatBlockProps {
  stats: Stats;
  className?: string;
  /** Column classes for the score grid, so narrow panels can show fewer per row. */
  layoutClassName?: string;
}

/**
 * Compact readout of the selected hero's six ability scores.
 *
 * Each entry names the ability, its score, and the bonus that score grants on
 * a twenty-sided check. The bonus is labelled `d20` so it is not mistaken for
 * an equipment effect, and stays visible instead of being a bare `(−1)`.
 */
export const StatBlock: React.FC<StatBlockProps> = ({
  stats,
  className = '',
  layoutClassName = 'grid-cols-3 sm:grid-cols-6',
}) => (
  <dl
    aria-label="Ability scores"
    className={`grid gap-2 ${layoutClassName} ${className}`.trim()}
  >
    {readStats(stats).map(({ stat, value }) => (
      <div
        key={stat}
        className="rounded-md border border-current px-2 py-1 text-center"
        title={statDescription(stat)}
      >
        <dt className="break-words text-[10px] font-semibold uppercase leading-tight tracking-wide">
          {statLabel(stat)}
        </dt>
        <dd className="text-sm font-bold" data-stat-value={stat}>
          {value}
        </dd>
        <dd className="text-[10px] font-normal" title="Bonus on twenty-sided die checks">
          d20 {formatModifier(statModifier(value))}
        </dd>
      </div>
    ))}
  </dl>
);
