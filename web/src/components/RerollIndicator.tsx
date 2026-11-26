import React from 'react';
import { Dices } from 'lucide-react';

interface RerollIndicatorProps {
  /** Adventure rerolls still available. */
  remaining: number;
  /** The run's total reroll budget. */
  max: number;
  className?: string;
  /** Background tint for the indicator, from the screen's theme tokens. */
  pillClassName?: string;
  /** Tone for the dice glyph, so the HUD can keep the accent colour. */
  iconClassName?: string;
}

/**
 * The adventure's remaining reroll budget.
 *
 * The dice glyph is decorative; the numbers are real text and the indicator
 * carries an accessible label, so the budget is never conveyed by an icon
 * alone. It stays in the HUD for the whole run, including successful turns, so
 * the player always knows how many second chances are left.
 */
export const RerollIndicator: React.FC<RerollIndicatorProps> = ({
  remaining,
  max,
  className = '',
  pillClassName = 'bg-black/15',
  iconClassName = '',
}) => (
  <div
    role="status"
    aria-label={`Rerolls remaining: ${remaining} of ${max}`}
    data-testid="reroll-indicator"
    data-remaining={remaining}
    className={`inline-flex items-center gap-1.5 px-3 py-2 text-sm font-semibold leading-none ${pillClassName} ${className}`.trim()}
  >
    <Dices
      aria-hidden="true"
      strokeWidth={1.5}
      className={`h-4 w-4 shrink-0 ${iconClassName}`.trim()}
    />
    <span aria-hidden="true" data-testid="rerolls-remaining" className="tabular-nums">
      {remaining}
    </span>
    <span aria-hidden="true" className="opacity-45">
      /
    </span>
    <span aria-hidden="true" className="tabular-nums opacity-70">
      {max}
    </span>
  </div>
);
