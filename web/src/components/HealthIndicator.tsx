import React from 'react';
import { HeartPulse } from 'lucide-react';

interface HealthIndicatorProps {
  health?: number;
  maxHealth?: number;
  /** Health lost on the last resolved failure, if any. */
  lastDamage?: number | null;
  className?: string;
  /** Background tint for the indicator, from the screen's theme tokens. */
  pillClassName?: string;
  /** Tone for the heart glyph, so the HUD can keep the accent colour. */
  iconClassName?: string;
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
  lastDamage = null,
  className = '',
  pillClassName = 'bg-black/15',
  iconClassName = '',
}) => (
  <div
    role="img"
    aria-label={`Health ${health} of ${maxHealth}${
      typeof lastDamage === 'number' && lastDamage > 0
        ? `. Lost ${lastDamage} health on the last failure.`
        : ''
    }`}
    data-testid="health-indicator"
    className={`inline-flex items-center gap-1.5 px-3 py-2 text-sm font-semibold leading-none ${pillClassName} ${className}`.trim()}
  >
    <HeartPulse
      aria-hidden="true"
      strokeWidth={1.5}
      className={`h-4 w-4 shrink-0 ${iconClassName}`.trim()}
    />
    <span aria-hidden="true" data-testid="health-value" className="tabular-nums">
      {health}
    </span>
    <span aria-hidden="true" className="opacity-45">
      /
    </span>
    <span aria-hidden="true" data-testid="health-max" className="tabular-nums opacity-70">
      {maxHealth}
    </span>
  </div>
);
