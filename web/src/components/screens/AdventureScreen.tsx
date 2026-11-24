
import React, { useEffect, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Progress } from '@/components/ui/progress';
import { useGame } from '../../contexts/GameContext';
import { CoinIndicator } from '../CoinIndicator';
import { HealthIndicator } from '../HealthIndicator';
import { ItemAutocompleteInput } from '../ItemAutocompleteInput';
import { RollIndicator } from '../RollIndicator';
import { RarityBadge } from '../RarityBadge';
import { ShopDrawer } from '../ShopDrawer';
import { StatBadge } from '../StatBadge';
import { StartOverButton } from '../StartOverButton';
import { HeroSheet } from '../HeroSheet';
import { SceneBackground } from '../SceneBackground';
import { staticScreenArt } from '../../utils/staticScreenArt';

export const AdventureScreen: React.FC = () => {
  const {
    gameState,
    gameMode,
    makeChoice,
    nextFloor,
    purchaseItem,
    startOver,
    rateLimitedUntil,
  } = useGame();
  const [textInput, setTextInput] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  const rateLimitSeconds = typeof rateLimitedUntil === 'number'
    ? Math.max(0, Math.ceil((rateLimitedUntil - now) / 1000))
    : 0;
  const isRateLimited = rateLimitSeconds > 0;

  useEffect(() => {
    if (!isRateLimited) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isRateLimited]);

  if (!gameState) {
    return null;
  }

  const getModeClasses = () => {
    if (gameMode === 'fantasy') {
      return {
        bg: 'bg-fantasy-gradient',
        card: 'bg-fantasy-surface border-fantasy-accent',
        text: 'text-fantasy-text',
        textMuted: 'text-fantasy-textMuted',
        font: 'fantasy-font',
        button: 'bg-fantasy-primaryStrong text-white hover:brightness-95',
        damage: 'text-amber-200',
        inputButton: 'border-fantasy-primary/60 bg-transparent text-fantasy-text hover:bg-fantasy-primary/25 hover:text-white'
      };
    } else {
      return {
        bg: 'bg-fun-gradient',
        card: 'bg-fun-surface border-fun-accent',
        text: 'text-fun-text',
        textMuted: 'text-fun-textMuted',
        font: 'fun-font',
        button: 'bg-fun-primaryStrong text-white hover:brightness-95',
        damage: 'text-amber-700',
        inputButton: 'border-fun-primary/60 bg-transparent text-fun-text hover:bg-fun-primary/20 hover:text-fun-text'
      };
    }
  };

  const classes = getModeClasses();
  const progressPercentage = (gameState.currentFloor / gameState.maxFloors) * 100;
  const isLastFloor = gameState.currentFloor >= gameState.maxFloors;
  const hasOptions = Boolean(gameState.options?.length);
  // The epilogue is a fixed screen, so give it committed art instead of
  // leaving the last encounter's backdrop (or a gradient) in place.
  const epilogueArt = gameState.isGameComplete
    ? staticScreenArt('epilogue', gameMode)
    : null;

  const submitChoice = async (choice: string) => {
    const trimmed = choice.trim();
    if (!trimmed || isSubmitting || isRateLimited || gameState.encounterResolved) return;

    setIsSubmitting(true);
    try {
      const succeeded = await makeChoice(trimmed);
      if (succeeded) {
        setTextInput('');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleTextSubmit = () => {
    void submitChoice(textInput);
  };

  const handleNextFloor = async () => {
    if (isSubmitting || isRateLimited) return;
    setIsSubmitting(true);
    try {
      await nextFloor();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className={`relative isolate min-h-screen ${classes.bg} ${classes.font} p-4`}>
      <SceneBackground
        imageUrl={epilogueArt?.url ?? gameState.encounterImageUrl}
        imageAlt={epilogueArt?.alt ?? gameState.encounterImageAlt}
        mode={gameMode}
      />
      <div className="mx-auto grid max-w-6xl gap-3 sm:gap-6 lg:grid-cols-[18rem_minmax(0,1fr)] lg:items-start">
        <div className="flex items-center justify-between gap-2 lg:col-span-2">
          <div className="flex flex-wrap items-center gap-2">
            <CoinIndicator coins={gameState.coins ?? 0} className={classes.text} />
            <HealthIndicator
              health={gameState.health ?? 0}
              maxHealth={gameState.maxHealth ?? 0}
              className={classes.text}
            />
            <ShopDrawer
              items={gameState.shop ?? []}
              coins={gameState.coins ?? 0}
              onPurchase={purchaseItem}
              className={`${classes.card} ${classes.text}`}
              textClassName={classes.text}
              mutedTextClassName={classes.textMuted}
              buttonClassName={classes.inputButton}
            />
          </div>
          <StartOverButton />
        </div>

        <aside
          aria-label="Hero sheet"
          className="min-w-0 lg:col-start-1 lg:row-start-2 lg:sticky lg:top-4"
        >
          <HeroSheet
            stats={gameState.stats}
            items={gameState.items ?? []}
            cardClassName={`${classes.card} ${classes.text}`}
            textClassName={classes.text}
            mutedTextClassName={classes.textMuted}
          />
        </aside>

        <div className="min-w-0 space-y-3 sm:space-y-6 lg:col-start-2 lg:row-start-2">
          <div className="text-center space-y-2 animate-fade-in sm:space-y-4">
            <div className="flex items-center justify-between">
              <h1 className={`text-2xl font-bold ${classes.text}`}>
                {gameState.heroName}'s Adventure
              </h1>
              <div className="text-right">
                <p className={`text-sm ${classes.textMuted}`}>
                  Floor {gameState.currentFloor} of {gameState.maxFloors}
                </p>
                <Progress value={progressPercentage} className="w-32" />
              </div>
            </div>

            <Card className={`${classes.card} min-w-0 shadow-lg`}>
              <CardContent className="p-4">
                <p className={`${classes.text} text-sm leading-relaxed break-words`}>
                  <span className="font-semibold">Your Hero:</span>{' '}
                  {gameState.characterDescription}
                </p>
              </CardContent>
            </Card>
          </div>

          <Card className={`${classes.card} min-w-0 shadow-lg animate-fade-in`}>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className={`${classes.text} text-xl`}>
                  {gameState.isGameComplete
                    ? 'Epilogue'
                    : gameState.encounterType === 'combat'
                      ? 'Combat Encounter'
                      : 'Story Encounter'}
                </CardTitle>
                {!gameState.isGameComplete && gameState.eventRarity && (
                  <RarityBadge rarity={gameState.eventRarity} className={classes.text} />
                )}
              </div>
            </CardHeader>
            <CardContent>
              <p className={`${classes.text} leading-relaxed text-lg break-words`}>
                {gameState.adventureText}
              </p>
              {!gameState.isGameComplete &&
                !gameState.encounterImageUrl &&
                gameState.encounterImageRequestUrl && (
                  <p className="mt-3 text-right">
                    <a
                      href={gameState.encounterImageRequestUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={`text-xs underline underline-offset-2 hover:opacity-80 ${classes.textMuted}`}
                    >
                      No art for this scene yet — request it
                    </a>
                  </p>
                )}
            </CardContent>
          </Card>

          <Card className={`${classes.card} min-w-0 shadow-lg animate-fade-in`}>
            <CardContent className="p-6 space-y-4">
              {isRateLimited && (
                <div
                  role="status"
                  className={`rounded-lg border p-3 text-sm ${
                    gameMode === 'fantasy'
                      ? 'border-fantasy-accent bg-fantasy-accent/10 text-fantasy-text'
                      : 'border-fun-accent bg-fun-accent/10 text-fun-text'
                  }`}
                >
                  Too many requests. Try again in {rateLimitSeconds}s.
                </div>
              )}
              {gameState.isGameComplete ? (
                <div className="text-center space-y-4">
                  <h3 className={`text-2xl font-bold ${classes.text}`}>
                    Adventure Complete!
                  </h3>
                  <Button
                    onClick={startOver}
                    className={`${classes.button} text-white px-8 py-3 text-lg`}
                  >
                    Begin New Adventure
                  </Button>
                </div>
              ) : gameState.encounterResolved ? (
                <div className="space-y-4">
                  <div
                    className={`rounded-lg border p-4 ${
                      gameState.lastOutcomeSuccess
                        ? 'border-emerald-500/40 bg-emerald-500/10'
                        : 'border-amber-500/40 bg-amber-500/10'
                    }`}
                  >
                    <h3 className={`text-lg font-semibold ${classes.text}`}>
                      {gameState.lastOutcomeSuccess ? 'Success' : 'Setback'}
                    </h3>
                    {gameState.lastRoll && (
                      <RollIndicator
                        roll={gameState.lastRoll}
                        className={`${classes.text} mt-2`}
                      />
                    )}
                    <p className={`${classes.text} leading-relaxed mt-2 break-words`}>
                      {gameState.lastOutcome}
                    </p>
                    {typeof gameState.lastDamage === 'number' && gameState.lastDamage > 0 && (
                      <p
                        role="status"
                        className={`mt-2 text-sm font-medium ${classes.damage}`}
                      >
                        Lost {gameState.lastDamage} health.
                      </p>
                    )}
                  </div>
                  <div className="text-center">
                    <Button
                      onClick={handleNextFloor}
                      disabled={isSubmitting || isRateLimited}
                      className={`${classes.button} text-white px-8`}
                    >
                      {isSubmitting
                        ? 'Loading...'
                        : isLastFloor
                          ? 'Finish Adventure'
                          : 'Continue to Next Floor'}
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="space-y-4">
                  {hasOptions && (
                    <>
                      <h3 className={`text-lg font-semibold ${classes.text}`}>
                        Suggested actions:
                      </h3>
                      <div className="grid gap-3 md:grid-cols-2">
                        {gameState.options?.map((option, index) => {
                          const optionStat = gameState.optionStats?.[index] ?? null;
                          return (
                            <Button
                              key={index}
                              onClick={() => void submitChoice(option)}
                              disabled={isSubmitting || isRateLimited}
                              className={`${classes.button} text-white p-4 h-auto w-full flex-wrap gap-2 whitespace-normal [overflow-wrap:anywhere] text-left leading-relaxed transition-all duration-300 hover:scale-105`}
                            >
                              <span>{option}</span>
                              {optionStat && <StatBadge stat={optionStat} />}
                            </Button>
                          );
                        })}
                      </div>
                      <div className="flex items-center gap-3">
                        <div className="h-px flex-1 bg-current opacity-20" />
                        <span className={`text-xs uppercase tracking-wide ${classes.textMuted}`}>
                          or
                        </span>
                        <div className="h-px flex-1 bg-current opacity-20" />
                      </div>
                    </>
                  )}
                  <h3 className={`text-lg font-semibold ${classes.text}`}>
                    {hasOptions ? 'Describe your own action:' : 'What do you do?'}
                  </h3>
                  <div className="flex space-x-2">
                    <ItemAutocompleteInput
                      value={textInput}
                      onChange={setTextInput}
                      onSubmit={handleTextSubmit}
                      items={gameState.items ?? []}
                      placeholder={
                        hasOptions
                          ? 'Describe something else you want to try...'
                          : 'Describe your action...'
                      }
                      disabled={isSubmitting || isRateLimited}
                      className={`${classes.card} ${classes.text}`}
                    />
                    <Button
                      onClick={handleTextSubmit}
                      disabled={!textInput.trim() || isSubmitting || isRateLimited}
                      className={`${classes.button} text-white`}
                    >
                      {isRateLimited ? 'Please wait...' : isSubmitting ? 'Resolving...' : 'Act'}
                    </Button>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
};
