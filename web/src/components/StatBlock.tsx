import React from 'react';
import type { Stats } from '../types/game';
import { readStats, statDescription, statLabel, statModifier } from '../utils/stats';
import { formatModifier } from '../utils/rolls';

interface StatBlockProps {
  stats: Stats;
  className?: string;
}

/**
 * Compact readout of the selected hero's six ability scores.
 *
 * Each entry names the ability, its score, and the d20 modifier the score
 * grants, so the player can see why a tagged action rolled the way it did.
 */
export const StatBlock: React.FC<StatBlockProps> = ({ stats, className = '' }) => (
  <dl
    aria-label="Ability scores"
    className={`grid grid-cols-3 gap-2 sm:grid-cols-6 ${className}`.trim()}
  >
    {readStats(stats).map(({ stat, value }) => (
      <div
        key={stat}
        className="rounded-md border border-current px-2 py-1 text-center"
        title={statDescription(stat)}
      >
        <dt className="text-[10px] font-semibold uppercase tracking-wide">
          {statLabel(stat)}
        </dt>
        <dd className="text-sm font-bold">
          <span data-stat-value={stat}>{value}</span>{' '}
          <span className="text-xs font-normal">({formatModifier(statModifier(value))})</span>
        </dd>
      </div>
    ))}
  </dl>
);
