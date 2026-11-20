import React from 'react';

interface CoinIndicatorProps {
  coins?: number;
  className?: string;
}

/**
 * The player's coin balance.
 *
 * The coin glyph is decorative; the number and the word "coins" are real text,
 * so the balance is readable without colour or emoji support. `role="status"`
 * announces the new balance when coins are banked.
 */
export const CoinIndicator: React.FC<CoinIndicatorProps> = ({ coins = 0, className = '' }) => (
  <div
    role="status"
    data-testid="coin-indicator"
    className={`inline-flex items-center gap-1.5 rounded-full border border-current bg-black/15 px-3 py-1 text-sm font-semibold ${className}`.trim()}
  >
    <span aria-hidden="true" className="text-base leading-none">
      🪙
    </span>
    <span data-testid="coin-count">{coins}</span>
    <span className="sr-only">coins</span>
  </div>
);
