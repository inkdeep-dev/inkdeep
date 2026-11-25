import React from 'react';
import type { RollResult } from '../types/game';
import { formatModifier, rollVerdict } from '../utils/rolls';

interface RollIndicatorProps {
  roll: RollResult;
  className?: string;
}

export const RollIndicator: React.FC<RollIndicatorProps> = ({ roll, className = '' }) => {
  const verdict = rollVerdict(roll);
  const modifier = formatModifier(roll.modifier);

  return (
    <div
      role="group"
      aria-label={`Dice roll: d20 rolled ${roll.die}, ${modifier} modifier, total ${roll.total} against difficulty ${roll.dc}. ${verdict}.`}
      className={`flex items-center gap-3 animate-dice-pop motion-reduce:animate-none ${className}`}
    >
      <span
        aria-hidden="true"
        className="relative flex h-12 w-12 shrink-0 items-center justify-center"
      >
        {/* A six-sided outline reads as a d6; the hexagonal icosahedron
            silhouette with its inner face triangle reads as a d20. */}
        <svg
          viewBox="0 0 48 48"
          className="absolute inset-0 h-full w-full"
          fill="none"
          aria-hidden="true"
        >
          <polygon
            points="24,2.5 43,13 43,35 24,45.5 5,35 5,13"
            fill="currentColor"
            fillOpacity="0.08"
            stroke="currentColor"
            strokeOpacity="0.6"
            strokeWidth="1.5"
            strokeLinejoin="round"
          />
          <polygon
            points="24,2.5 43,35 5,35"
            fill="currentColor"
            fillOpacity="0.08"
            stroke="currentColor"
            strokeOpacity="0.35"
            strokeWidth="1"
            strokeLinejoin="round"
          />
        </svg>
        <span className="relative text-xl font-bold leading-none">{roll.die}</span>
      </span>
      <div aria-hidden="true" className="min-w-0">
        <p className="text-sm font-semibold">{verdict}</p>
        <p className="text-xs opacity-75">
          d20 {roll.die} {modifier} = {roll.total} vs DC {roll.dc}
        </p>
      </div>
    </div>
  );
};
