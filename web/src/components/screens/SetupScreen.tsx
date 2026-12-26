import React, { useEffect, useState } from 'react';
import { ArrowRight, Moon, Palette } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { ContentOptOut, ContentTone, GameMode, GameOptions } from '../../types/game';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { ByokPanel } from '../ByokPanel';
import { ContentSettingsDialog } from '../ContentSettingsDialog';
import { RulesDialog } from '../RulesDialog';
import { useSharedBudget } from '../../hooks/useSharedBudget';
import { gameTheme } from '../../theme/gameTheme';

/** Name used when the player does not care to type one of their own. */
const DEFAULT_HERO_NAME = 'Hero';

export const SetupScreen: React.FC = () => {
  const { startGame, gameMode, setGameMode, rateLimitedUntil, quotaNotice, byok } = useGame();
  const [heroName, setHeroName] = useState(DEFAULT_HERO_NAME);
  const [tone, setTone] = useState<ContentTone>('standard');
  const [optOuts, setOptOuts] = useState<ContentOptOut[]>([]);
  const [customBoundary, setCustomBoundary] = useState('');
  const [now, setNow] = useState(() => Date.now());
  const { budget } = useSharedBudget(rateLimitedUntil);

  const rateLimitSeconds = typeof rateLimitedUntil === 'number'
    ? Math.max(0, Math.ceil((rateLimitedUntil - now) / 1000))
    : 0;
  const isRateLimited = rateLimitSeconds > 0;
  const isBlocked = isRateLimited || Boolean(quotaNotice);
  const exhausted = Boolean(
    (budget?.tokens.enabled && budget.tokens.remaining === 0) ||
      (!budget?.tokens.enabled && budget?.enabled && budget.remaining === 0)
  );
  const showProviderPanel =
    !budget || budget.byok.required || budget.byok.accepted;

  useEffect(() => {
    if (!isRateLimited) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isRateLimited]);

  const handleModeChange = (mode: GameMode) => {
    setGameMode(mode);
  };

  const handleStartGame = () => {
    if (!heroName.trim() || isBlocked) {
      return;
    }
    
    const options: GameOptions = {
      mode: gameMode,
      heroName: heroName.trim(),
      boundaries: {
        tone,
        optOuts,
        custom: customBoundary.trim(),
      },
    };
    
    startGame(options);
  };

  const classes = gameTheme(gameMode);

  return (
    <div
      className={`relative isolate flex min-h-screen items-center justify-center p-4 sm:p-6 transition-colors duration-300 ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="setup" mode={gameMode} />
      <div aria-hidden="true" className={`pointer-events-none fixed inset-0 z-0 ${classes.scrim}`} />
      <Card
        className={`relative z-10 w-full max-w-md rounded-sm motion-reduce:animate-none animate-fade-in ${classes.panel} ${classes.text}`}
      >
        <CardHeader className="space-y-3 pb-2 text-center">
          <p className={`text-[10px] font-medium uppercase tracking-[0.3em] ${classes.accent}`}>
            Setup
          </p>
          <h1 className={`text-3xl font-medium leading-tight ${classes.display}`}>
            Prepare Your Journey
          </h1>
          <p className={`text-sm leading-relaxed ${classes.muted}`}>
            Choose your adventure style and name your hero
          </p>
        </CardHeader>

        <CardContent className="space-y-6">
          <div className="space-y-3">
            <h3 className={`text-[10px] font-medium uppercase tracking-[0.22em] ${classes.muted}`}>
              Adventure Mode
            </h3>
            <div className="grid grid-cols-2 gap-3">
              <Button
                variant="outline"
                onClick={() => handleModeChange('fantasy')}
                aria-pressed={gameMode === 'fantasy'}
                className={`h-20 flex flex-col gap-1.5 rounded-sm border bg-transparent text-[11px] font-medium uppercase tracking-[0.14em] transition-[background-color,border-color,color,transform] duration-200 ease-out active:translate-y-px active:duration-75 motion-reduce:transition-none ${
                  gameMode === 'fantasy' ? classes.selected : classes.secondary
                }`}
              >
                <Moon aria-hidden="true" strokeWidth={1.5} className="h-5 w-5" />
                <span>Fantasy Mode</span>
              </Button>

              <Button
                variant="outline"
                onClick={() => handleModeChange('fun')}
                aria-pressed={gameMode === 'fun'}
                className={`h-20 flex flex-col gap-1.5 rounded-sm border bg-transparent text-[11px] font-medium uppercase tracking-[0.14em] transition-[background-color,border-color,color,transform] duration-200 ease-out active:translate-y-px active:duration-75 motion-reduce:transition-none ${
                  gameMode === 'fun' ? classes.selected : classes.secondary
                }`}
              >
                <Palette aria-hidden="true" strokeWidth={1.5} className="h-5 w-5" />
                <span>Fun Mode</span>
              </Button>
            </div>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="heroName"
              className={`text-[10px] font-medium uppercase tracking-[0.22em] ${classes.muted}`}
            >
              Hero Name
            </label>
            <Input
              id="heroName"
              type="text"
              placeholder="Enter your hero's name..."
              value={heroName}
              onChange={(e) => setHeroName(e.target.value)}
              onFocus={(e) => e.currentTarget.select()}
              className={`h-11 rounded-sm border-2 focus:ring-2 ${classes.field}`}
              maxLength={30}
            />
            <div className="flex flex-wrap items-center justify-end gap-x-2">
              <ContentSettingsDialog
                theme={classes}
                tone={tone}
                optOuts={optOuts}
                custom={customBoundary}
                onToneChange={setTone}
                onOptOutsChange={setOptOuts}
                onCustomChange={setCustomBoundary}
              />
              <RulesDialog theme={classes} />
            </div>
          </div>

          {showProviderPanel && (
            <ByokPanel
              theme={classes}
              budget={budget}
              defaultOpen={exhausted || Boolean(quotaNotice?.recoverable)}
            />
          )}

          {isRateLimited && (
            <div
              role="status"
              className={`rounded-sm border px-4 py-3 text-xs tracking-wide ${classes.notice}`}
            >
              Too many requests. Try again in {rateLimitSeconds}s.
            </div>
          )}

          {quotaNotice && (
            <div
              role="status"
              className={`rounded-sm border px-4 py-3 text-xs leading-relaxed tracking-wide ${classes.notice}`}
            >
              {quotaNotice.message}
              {quotaNotice.recoverable && !byok && (
                <p className="mt-1">Use your own key to keep playing.</p>
              )}
            </div>
          )}

          <Button
            onClick={handleStartGame}
            disabled={!heroName.trim() || isBlocked}
            className={`group/cta h-auto w-full justify-center gap-3 rounded-sm border bg-transparent px-6 py-3 text-[11px] font-medium uppercase tracking-[0.16em] transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none ${classes.cta}`}
          >
            {isRateLimited ? 'Please wait...' : quotaNotice ? 'Limit reached' : 'Embark on Adventure'}
            <span
              aria-hidden="true"
              className="transition-transform duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/cta:translate-x-0.5 group-focus-visible/cta:translate-x-1"
            >
              <ArrowRight strokeWidth={1.75} className="h-3.5 w-3.5" />
            </span>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
};
