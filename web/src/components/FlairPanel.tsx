import React from 'react';
import { Sparkles } from 'lucide-react';
import type { GameTheme } from '../theme/gameTheme';
import { flairTitle, flairToNextFlourish } from '../utils/flair';

interface FlairPanelProps {
  flair?: number;
  maxFlair?: number;
  flairPerFlourish?: number;
  flourishes?: number;
  maxFlourishes?: number;
  /** Whether the player has readied a Flourish for the next action. */
  armed: boolean;
  /** Whether a Flourish can be spent right now. */
  canSpend: boolean;
  disabled?: boolean;
  onToggleFlourish: () => void;
  theme: GameTheme;
  /** Positive Flair gained by the latest action, for a floating receipt. */
  flairGain?: number | null;
  /** Increments to replay the gain feedback. */
  flairPulseKey?: number;
  /** Index of the Flourish pip earned by the latest action. */
  newFlourishIndex?: number | null;
  /** Increments to replay the pip highlight. */
  flourishPulseKey?: number;
  className?: string;
}

/**
 * The run's improvisation reward: a Flair meter, its legend title, and the
 * Flourish charges earned at each threshold.
 *
 * The meter carries real text (score, title, counts) and a labelled
 * progressbar, so the reward never depends on colour or animation alone.
 */
export const FlairPanel: React.FC<FlairPanelProps> = ({
  flair = 0,
  maxFlair = 30,
  flairPerFlourish = 5,
  flourishes = 0,
  maxFlourishes = 2,
  armed,
  canSpend,
  disabled = false,
  onToggleFlourish,
  theme,
  flairGain = null,
  flairPulseKey = 0,
  newFlourishIndex = null,
  flourishPulseKey = 0,
  className = '',
}) => {
  const score = Math.max(0, flair);
  const cap = Math.max(1, maxFlair);
  const meterValue = Math.min(score, cap);
  const chargeSlots = Math.max(0, maxFlourishes);
  const held = Math.min(Math.max(0, flourishes), chargeSlots);
  const meterPercent = (meterValue / cap) * 100;
  const nextCharge = flairToNextFlourish(
    score,
    flairPerFlourish,
    held,
    chargeSlots,
    cap
  );
  const nextChargeText =
    nextCharge === null
      ? held >= chargeSlots
        ? 'Every Flourish charge is ready.'
        : 'The run has reached its Flair cap.'
      : `${nextCharge} more Flair for a Flourish.`;

  const toggleLabel = armed
    ? 'Flourish armed'
    : held > 0
      ? 'Ready a Flourish'
      : 'No Flourish ready';

  return (
    <section
      aria-label="Flair meter"
      className={`min-w-0 rounded-sm p-4 ${theme.panel} ${theme.text} ${className}`.trim()}
    >
      <div className="flex items-baseline justify-between gap-2">
        <p className={`text-[10px] font-medium uppercase tracking-[0.22em] ${theme.accent}`}>
          Flair
        </p>
        <div className="relative">
          <p className={`text-[11px] tabular-nums ${theme.muted}`}>
            {score} / {cap}
          </p>
          {flairGain !== null && flairGain > 0 && (
            <span
              key={flairPulseKey}
              aria-hidden="true"
              data-testid="flair-gain"
              className={`flair-gain-float pointer-events-none absolute right-0 top-0 text-[11px] font-semibold tabular-nums ${theme.accent}`}
            >
              +{flairGain}
            </span>
          )}
        </div>
      </div>

      <p className={`mt-1 break-words text-lg leading-tight ${theme.display}`}>
        {flairTitle(score)}
      </p>

      <div
        role="progressbar"
        aria-label="Flair"
        aria-valuemin={0}
        aria-valuemax={cap}
        aria-valuenow={meterValue}
        className={`mt-3 h-1.5 w-full overflow-hidden rounded-full ${
          flairGain !== null && flairGain > 0 ? 'flair-meter-pulse' : ''
        } ${theme.progressTrack}`.trim()}
      >
        <div
          data-testid="flair-fill"
          className={`h-full rounded-full transition-[width] duration-500 ease-out motion-reduce:transition-none ${theme.progressFill}`}
          style={{ width: `${meterPercent}%` }}
        />
      </div>

      <p className={`mt-2 text-[11px] leading-relaxed ${theme.muted}`}>
        Improvise in your own words to earn Flair. {nextChargeText}
      </p>

      <div className={`mt-4 border-t pt-4 ${theme.divider}`}>
        <div className="flex items-baseline justify-between gap-2">
          <p className={`text-[10px] font-medium uppercase tracking-[0.22em] ${theme.muted}`}>
            Flourishes
          </p>
          <p className={`text-[11px] tabular-nums ${theme.muted}`}>
            {held} / {chargeSlots}
          </p>
        </div>

        <div aria-hidden="true" className="mt-2 flex gap-1.5">
          {Array.from({ length: chargeSlots }, (_, index) => (
            <span
              key={`${index}-${index === newFlourishIndex ? flourishPulseKey : 0}`}
              data-testid="flourish-pip"
              data-filled={index < held ? 'true' : 'false'}
              className={`h-2 flex-1 rounded-full ${
                index < held ? theme.progressFill : theme.progressTrack
              } ${index === newFlourishIndex ? 'flair-pip-earned' : ''}`.trim()}
            />
          ))}
        </div>
        <p className="sr-only">
          {held} of {chargeSlots} Flourishes ready.
        </p>

        <button
          type="button"
          aria-pressed={armed}
          disabled={!canSpend || disabled}
          onClick={onToggleFlourish}
          className={`mt-3 inline-flex h-9 w-full items-center justify-center gap-1.5 rounded-sm border px-3 text-[10px] font-medium uppercase tracking-[0.16em] transition-[background-color,border-color,color] duration-200 ease-out motion-reduce:transition-none disabled:cursor-not-allowed disabled:opacity-40 ${
            armed ? theme.selected : theme.secondary
          }`}
        >
          <Sparkles aria-hidden="true" strokeWidth={1.75} className="h-3.5 w-3.5" />
          {toggleLabel}
        </button>

        <p className={`mt-2 text-[11px] leading-relaxed ${theme.muted}`}>
          A Flourish rolls 2d20 and keeps the best die.
        </p>
      </div>
    </section>
  );
};
