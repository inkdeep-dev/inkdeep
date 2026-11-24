import React from 'react';
import type { GameMode } from '../types/game';
import { staticScreenArt, type StaticScreen } from '../utils/staticScreenArt';
import { SceneBackground } from './SceneBackground';

interface StaticScreenBackgroundProps {
  screen: StaticScreen;
  mode: GameMode;
}

/** Full-viewport art for a screen that is not driven by encounter matching. */
export const StaticScreenBackground: React.FC<StaticScreenBackgroundProps> = ({
  screen,
  mode,
}) => {
  const art = staticScreenArt(screen, mode);
  return (
    <SceneBackground
      imageUrl={art?.url}
      imageAlt={art?.alt}
      mode={screen === 'landing' ? 'fantasy' : mode}
    />
  );
};
