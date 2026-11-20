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
        className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border-2 border-current text-xl font-bold"
      >
        {roll.die}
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
