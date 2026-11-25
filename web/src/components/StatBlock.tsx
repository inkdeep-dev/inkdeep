import React from 'react';
import {
  Brain,
  Dumbbell,
  Eye,
  HeartPulse,
  MessageCircle,
  Wind,
  type LucideIcon,
} from 'lucide-react';
import type { Stat, Stats } from '../types/game';
import { readStats, statDescription, statLabel, statModifier } from '../utils/stats';
import { formatModifier } from '../utils/rolls';
import { gameTheme, type GameTheme } from '../theme/gameTheme';

interface StatBlockProps {
  stats: Stats;
  className?: string;
  /** Column classes for the score grid, so narrow panels can show fewer per row. */
  layoutClassName?: string;
  /** Theme tokens for the current mode. */
  theme?: GameTheme;
}

/**
 * Decorative glyph per ability, chosen for a distinct silhouette at row size.
 *
 * The ability name stays in the `dt`, so the icon never carries meaning on its
 * own and is hidden from assistive technology.
 */
const STAT_ICONS: Record<Stat, LucideIcon> = {
  strength: Dumbbell,
  dexterity: Wind,
  constitution: HeartPulse,
  intelligence: Brain,
  wisdom: Eye,
  charisma: MessageCircle,
};

/**
 * Readout of the selected hero's six ability scores.
 *
 * Each entry reads as a journal line: the ability name above its score, with
 * the bonus that score grants on a twenty-sided check beside it. The bonus is
 * labelled `d20` so it is not mistaken for an equipment effect. A uniquely
 * highest ability is marked with a gold edge and score instead of a border
 * around every tile.
 */
export const StatBlock: React.FC<StatBlockProps> = ({
  stats,
  className = '',
  layoutClassName = 'grid-cols-3 sm:grid-cols-6',
  theme,
}) => {
  const classes = theme ?? gameTheme('fantasy');
  const entries = readStats(stats);
  const highest = Math.max(...entries.map((entry) => entry.value));
  const highestIsUnique =
    entries.filter((entry) => entry.value === highest).length === 1;

  return (
    <dl
      aria-label="Ability scores"
      className={`grid gap-x-4 ${layoutClassName} ${className}`.trim()}
    >
      {entries.map(({ stat, value }, index) => {
        const Icon = STAT_ICONS[stat];
        const isHighest = highestIsUnique && value === highest;
        const isLastRow = index >= entries.length - 2;

        return (
          <div
            key={stat}
            data-highest={isHighest ? 'true' : undefined}
            title={statDescription(stat)}
            className={`relative flex min-w-0 flex-col py-1.5 ${
              isHighest
                ? 'before:pointer-events-none before:absolute before:inset-y-1 before:-left-2 before:w-[2px] before:rounded-full before:content-[""] ' +
                  classes.highestEdge
                : ''
            } ${isLastRow ? '' : `border-b ${classes.divider}`}`}
          >
            <dt
              className={`flex min-w-0 items-center gap-1.5 text-[10px] font-medium uppercase leading-tight tracking-[0.12em] ${
                isHighest ? classes.text : classes.muted
              }`}
            >
              <Icon
                aria-hidden="true"
                data-stat-icon={stat}
                strokeWidth={1.75}
                className="h-3 w-3 shrink-0 opacity-70"
              />
              <span className="break-words">{statLabel(stat)}</span>
            </dt>
            <dd
              className="mt-1.5 flex items-baseline gap-1.5"
              data-stat-value={stat}
            >
              <span
                data-stat-score={stat}
                className={`text-2xl font-semibold leading-none tabular-nums ${classes.display} ${
                  isHighest ? classes.highestScore : classes.text
                }`}
              >
                {value}
              </span>
              <span
                aria-hidden="true"
                className={`h-3 w-px shrink-0 ${
                  isHighest ? classes.highestRule : classes.tick
                }`}
              />
              <span
                data-stat-modifier={stat}
                title="Bonus on twenty-sided die checks"
                className={`font-mono text-[10px] leading-none tabular-nums ${classes.modifier}`}
              >
                d20 {formatModifier(statModifier(value))}
              </span>
            </dd>
          </div>
        );
      })}
    </dl>
  );
};
