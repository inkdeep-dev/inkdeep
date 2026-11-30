import React from 'react';
import { ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { RepoLink } from '../RepoLink';
import { gameTheme } from '../../theme/gameTheme';

/**
 * The title screen is the brand's front door, so it keeps the dark editorial
 * identity in both modes; only the committed art changes behind it.
 */
export const LandingScreen: React.FC = () => {
  const { gameMode, setCurrentScreen } = useGame();
  const classes = gameTheme('fantasy');

  return (
    <div
      className={`relative isolate flex min-h-screen items-center justify-center ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="landing" mode={gameMode} />
      <div aria-hidden="true" className={`pointer-events-none fixed inset-0 -z-10 ${classes.scrim}`} />
      <div
        className={`relative z-10 mx-auto max-w-2xl space-y-10 px-6 py-16 text-center motion-reduce:animate-none animate-fade-in ${classes.text}`}
      >
        <div className="space-y-5">
          <p className={`text-[11px] font-medium uppercase tracking-[0.34em] ${classes.accent}`}>
            A Solo Text Adventure
          </p>
          <h1
            className={`text-6xl font-medium leading-none tracking-[0.14em] md:text-8xl ${classes.display}`}
          >
            INKDEEP
          </h1>
          <span aria-hidden="true" className={`mx-auto block h-px w-16 ${classes.rule}`} />
          <p className={`text-lg leading-snug md:text-xl ${classes.muted}`}>
            The dungeon writes back.
          </p>
          <p className={`mx-auto max-w-xl text-sm leading-relaxed md:text-base ${classes.muted}`}>
            Pick a hero, then type what you do. The dice decide how it lands. Rooms are invented as
            you reach them, and the dungeon master comments on your choices.
          </p>
        </div>

        <div>
          <Button
            onClick={() => setCurrentScreen('setup')}
            className={`group/cta h-auto justify-center gap-3 rounded-sm border bg-transparent px-10 py-4 text-[12px] font-medium uppercase tracking-[0.18em] transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none ${classes.cta}`}
          >
            Enter the dungeon
            <span
              aria-hidden="true"
              className="transition-transform duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/cta:translate-x-0.5 group-focus-visible/cta:translate-x-1"
            >
              <ArrowRight strokeWidth={1.75} className="h-4 w-4" />
            </span>
          </Button>
        </div>

        <div className="space-y-3">
          <p className={`text-[10px] uppercase tracking-[0.26em] ${classes.muted}`}>
            Fantasy or funny. Improvising helps.
          </p>
          <RepoLink
            theme={classes}
            lead="Built in the open — source, docs, and contribution guide on"
            className="text-[11px]"
          />
        </div>
      </div>
    </div>
  );
};
