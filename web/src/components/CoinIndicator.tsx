import React from 'react';
import { Coins } from 'lucide-react';

interface CoinIndicatorProps {
  coins?: number;
  className?: string;
  /** Background tint for the indicator, from the screen's theme tokens. */
  pillClassName?: string;
  /** Tone for the coin glyph, so the HUD can keep the accent colour. */
  iconClassName?: string;
}

/**
 * The player's coin balance.
 *
 * The coin glyph is decorative; the number and the word "coins" are real text,
 * so the balance is readable without colour or an icon font. `role="status"`
 * announces the new balance when coins are banked.
 */
export const CoinIndicator: React.FC<CoinIndicatorProps> = ({
  coins = 0,
  className = '',
  pillClassName = 'bg-black/15',
  iconClassName = '',
}) => (
  <div
    role="status"
    data-testid="coin-indicator"
    className={`inline-flex items-center gap-1.5 px-3 py-2 text-sm font-semibold leading-none ${pillClassName} ${className}`.trim()}
  >
    <Coins
      aria-hidden="true"
      data-testid="coin-icon"
      strokeWidth={1.5}
      className={`h-4 w-4 shrink-0 ${iconClassName}`.trim()}
    />
    <span data-testid="coin-count" className="tabular-nums">
      {coins}
    </span>
    <span className="sr-only">coins</span>
  </div>
);
