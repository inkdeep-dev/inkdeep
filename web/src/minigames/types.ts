import type { FC } from 'react';

/**
 * Props every minigame receives from the host.
 *
 * `onCoin` reports collected coins as they are earned, so a round that is cut
 * short by an arriving response still keeps what the player already grabbed.
 */
export interface MinigameProps {
  onCoin: (count?: number) => void;
}

export interface MinigameDefinition {
  /** Stable identifier used for keys and analytics. */
  id: string;
  /** Player-facing name. */
  name: string;
  /** One line explaining the controls. */
  description: string;
  /** How long a round lasts, in milliseconds. */
  durationMs: number;
  component: FC<MinigameProps>;
}
