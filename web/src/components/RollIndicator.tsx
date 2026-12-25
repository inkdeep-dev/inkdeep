import React from 'react';
import type { RollResult } from '../types/game';
import { formatModifier, rollVerdict } from '../utils/rolls';
import { statLabel } from '../utils/stats';

interface RollIndicatorProps {
  roll: RollResult;
  /** The discarded roll, shown as a receipt after a check reroll. */
  rerolledFrom?: RollResult | null;
  className?: string;
  /** Reveal stage: 0 die, 1 modifier, 2 verdict. Omit for the final receipt. */
  revealStep?: number;
}

/** True when the improvisation bonus alone changed success into failure or back. */
const improvisationFlipped = (roll: RollResult): boolean => {
  if (roll.improvisation === 0) return false;
  // Natural 1s and 20s override the total, so the bonus cannot claim the flip.
  if (roll.die === 1 || roll.die === 20) return false;
  const withoutBonus = roll.total - roll.improvisation;
  return (roll.total >= roll.dc) !== (withoutBonus >= roll.dc);
};

export const RollIndicator: React.FC<RollIndicatorProps> = ({
  roll,
  rerolledFrom = null,
  className = '',
  revealStep,
}) => {
  const staged = revealStep !== undefined;
  const showDiscardedOnly = staged && revealStep === 0 && rerolledFrom !== null;
  const showModifier = !staged || revealStep >= 1;
  const showVerdict = !staged || revealStep >= 2;
  const verdict = rollVerdict(roll);
  const modifier = formatModifier(roll.modifier);
  const hasFlourish = roll.flourish && roll.rolls.length > 1;
  const diceText = hasFlourish
    ? `2d20 ${roll.rolls.join(', ')} keep ${roll.die}`
    : `d20 ${roll.die}`;
  // `roll.modifier` already folds in the improvisation bonus, so show the two
  // addends separately: a "+2" next to "Improvised +1" otherwise reads as +3.
  const abilityModifier = roll.modifier - roll.improvisation;
  let arithmetic = `${diceText}`;
  if (roll.improvisation !== 0) {
    if (abilityModifier !== 0) arithmetic += ` ${formatModifier(abilityModifier)}`;
    arithmetic += ` ${formatModifier(roll.improvisation)} improv`;
  } else {
    arithmetic += ` ${modifier}`;
  }
  arithmetic += ` = ${roll.total} vs DC ${roll.dc}`;
  const flipped = improvisationFlipped(roll);

  const explanation =
    roll.die === 20
      ? 'Natural 20 always succeeds.'
      : roll.die === 1
        ? 'Natural 1 always fails.'
        : roll.success
          ? `${roll.total} meets or beats DC ${roll.dc}.`
          : `${roll.total} falls short of DC ${roll.dc}.`;

  const rollWord = hasFlourish
    ? `2d20 rolled ${roll.rolls.join(' and ')}, kept ${roll.die}`
    : `d20 rolled ${roll.die}`;
  const ability = roll.stat ? ` using ${statLabel(roll.stat)}` : '';
  const improvisation =
    roll.improvisation !== 0
      ? `, ${formatModifier(roll.improvisation)} of it from improvisation`
      : '';
  const flipNote = flipped ? ' Improvisation flipped the outcome.' : '';
  const rerollNote = rerolledFrom
    ? ` Rerolled from ${rerolledFrom.die} to ${roll.die}.`
    : '';
  const note = roll.note ? ` ${roll.note}` : '';

  return (
    <div
      role="group"
      aria-label={`Dice roll: ${rollWord}${ability}, ${modifier} modifier${improvisation}, total ${roll.total} against difficulty ${roll.dc}. ${verdict}.${flipNote}${rerollNote}${note}`}
      className={`flex items-start gap-3 ${staged ? 'dice-reveal' : 'animate-dice-pop motion-reduce:animate-none'} ${className}`.trim()}
    >
      {showDiscardedOnly ? (
        <p
          aria-hidden="true"
          data-testid="discarded-die"
          className="text-sm font-semibold leading-none"
        >
          Discarded die: {rerolledFrom?.die}
        </p>
      ) : (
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
          {hasFlourish && (
            <span
              aria-hidden="true"
              className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full border border-current px-1 text-[8px] font-semibold uppercase leading-none"
            >
              2d
            </span>
          )}
        </span>
      )}
      <div aria-hidden="true" className="min-w-0">
        {showVerdict && (
          <p
            data-testid="roll-verdict"
            className={`text-sm font-semibold ${staged ? 'verdict-stamp' : ''}`.trim()}
          >
            {verdict}
          </p>
        )}
        {showModifier && <p className="text-xs opacity-75">{arithmetic}</p>}
        {showVerdict && (
          <p data-testid="roll-explanation" className="mt-0.5 text-[11px] opacity-75">
            {explanation}
          </p>
        )}

        {showVerdict && rerolledFrom && (
          <p data-testid="roll-rerolled" className="mt-1 text-[11px] font-semibold">
            Rerolled: {rerolledFrom.die} → {roll.die}
          </p>
        )}

        {showVerdict && (roll.stat || roll.improvisation !== 0 || hasFlourish) && (
          <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px] font-medium uppercase tracking-[0.14em]">
            {roll.stat && (
              <span data-testid="roll-stat" className="opacity-80">
                {statLabel(roll.stat)}
              </span>
            )}
            {roll.improvisation !== 0 && (
              <span data-testid="roll-improvisation" className="font-semibold">
                Improvised {formatModifier(roll.improvisation)}
              </span>
            )}
            {hasFlourish && (
              <span data-testid="roll-flourish" className="opacity-80">
                Flourish
              </span>
            )}
          </div>
        )}

        {showVerdict && roll.note && (
          <p data-testid="roll-note" className="mt-1 text-xs italic opacity-75">
            {roll.note}
          </p>
        )}

        {showVerdict && flipped && (
          <p
            data-testid="roll-flip"
            className="mt-1 text-[11px] font-medium leading-snug"
          >
            Improvisation flipped this roll.
          </p>
        )}
      </div>
    </div>
  );
};
