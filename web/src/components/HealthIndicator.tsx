import React from 'react';

interface HealthIndicatorProps {
  health?: number;
  maxHealth?: number;
  className?: string;
}

/**
 * The hero's remaining health.
 *
 * The heart glyph is decorative. The numbers are real text, and the whole
 * indicator carries an accessible label, so health is never conveyed by colour
 * or an icon alone.
 */
export const HealthIndicator: React.FC<HealthIndicatorProps> = ({
  health = 0,
  maxHealth = 0,
  className = '',
}) => (
  <div
    role="img"
    aria-label={`Health ${health} of ${maxHealth}`}
    data-testid="health-indicator"
    className={`inline-flex items-center gap-1.5 rounded-full border border-current bg-black/15 px-3 py-1 text-sm font-semibold ${className}`.trim()}
  >
    <span aria-hidden="true" className="text-base leading-none">
      ❤️
    </span>
    <span aria-hidden="true" data-testid="health-value">
      {health}
    </span>
    <span aria-hidden="true">/</span>
    <span aria-hidden="true" data-testid="health-max">
      {maxHealth}
    </span>
  </div>
);
