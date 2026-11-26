import React, { useEffect, useState } from 'react';
import { ArrowRight, LoaderCircle, Sparkles } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { CoinIndicator } from '../CoinIndicator';
import { FlairPanel } from '../FlairPanel';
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
import { flairTitle } from '../../utils/flair';
import { gameTheme } from '../../theme/gameTheme';

/**
 * Column count for the suggestion grid, chosen from the number of actions so a
 * row never ends with a lone card stretched across the full width.
 *
 * One action fills the line, two and four pair up, and three or more use a
 * three-column rhythm on wide screens and two columns on tablets.
 */
const actionGridClassName = (count: number): string => {
  if (count <= 1) return 'grid-cols-1';
  if (count === 2 || count === 4) return 'grid-cols-1 sm:grid-cols-2';
  return 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-3';
};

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
  // A Flourish is readied in the right rail, then spent by the next action.
  const [flourishArmed, setFlourishArmed] = useState(false);
  // Which suggestion, if any, is currently being resolved. The custom action
  // leaves this null and reports progress through the Act button instead.
  const [pendingOption, setPendingOption] = useState<number | null>(null);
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

  const classes = gameTheme(gameMode);
  const isComplete = Boolean(gameState.isGameComplete);
  const isLastFloor = gameState.currentFloor >= gameState.maxFloors;
  const options = gameState.options ?? [];
  const hasOptions = options.length > 0;
  const inventory = gameState.items ?? [];
  const floorCount = Math.max(1, gameState.maxFloors);
  const healthNow = gameState.health ?? 0;
  const healthMax = gameState.maxHealth ?? 0;
  const flair = gameState.flair ?? 0;
  const maxFlair = gameState.maxFlair ?? 30;
  const flairPerFlourish = gameState.flairPerFlourish ?? 5;
  const flourishes = gameState.flourishes ?? 0;
  const maxFlourishes = gameState.maxFlourishes ?? 2;
  const canSpendFlourish =
    !isComplete && !gameState.encounterResolved && flourishes > 0;
  const isFlourishArmed = flourishArmed && canSpendFlourish;
  const epilogueTitle = gameState.epilogueTitle ?? flairTitle(flair);
  // Below roughly a third, the readout switches to the warning tone so a
  // dangerous run is visible at a glance instead of only by reading numbers.
  const isHealthLow = healthMax > 0 && healthNow / healthMax <= 0.34;
  // The epilogue is a fixed screen, so give it committed art instead of
  // leaving the last encounter's backdrop (or a gradient) in place.
  const epilogueArt = isComplete ? staticScreenArt('epilogue', gameMode) : null;

  const summary = [
    {
      label: 'Floors',
      value: `${gameState.currentFloor} of ${gameState.maxFloors}`,
    },
    { label: 'Health', value: `${gameState.health ?? 0} / ${gameState.maxHealth ?? 0}` },
    { label: 'Coins', value: `${gameState.coins ?? 0}` },
    { label: 'Flair', value: `${flair}` },
    { label: 'Items', value: `${inventory.length}` },
  ];

  // A one-sentence epilogue drawn only from figures the completed game already
  // carries: floors cleared, health left, coins, and carried items.
  const itemsCarried = inventory.length;
  const coinsHeld = gameState.coins ?? 0;
  const floorsCleared =
    `${gameState.currentFloor} of ${gameState.maxFloors} ` +
    `${gameState.maxFloors === 1 ? 'floor' : 'floors'}`;
  const closingCounts =
    `${coinsHeld} ${coinsHeld === 1 ? 'coin' : 'coins'} and ` +
    `${itemsCarried} ${itemsCarried === 1 ? 'item' : 'items'}`;
  const completionSummary =
    healthMax > 0
      ? `${gameState.heroName} cleared ${floorsCleared}, ending with ${healthNow} of ` +
        `${healthMax} health, ${closingCounts}.`
      : `${gameState.heroName} cleared ${floorsCleared}, ending with ${closingCounts}.`;

  const submitChoice = async (choice: string, optionIndex: number | null = null) => {
    const trimmed = choice.trim();
    if (!trimmed || isSubmitting || isRateLimited || gameState.encounterResolved) return;

    setIsSubmitting(true);
    setPendingOption(optionIndex);
    try {
      const succeeded = await makeChoice(trimmed, isFlourishArmed);
      if (succeeded) {
        setTextInput('');
        setFlourishArmed(false);
      }
    } finally {
      setIsSubmitting(false);
      setPendingOption(null);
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

  const outlinedCta =
    'border bg-transparent transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none disabled:opacity-40';

  const ctaClassName =
    `${outlinedCta} h-auto rounded-sm px-8 py-3 text-[11px] font-medium uppercase tracking-[0.16em] ${classes.cta}`;

  return (
    <div className={`relative isolate min-h-screen p-4 sm:p-6 ${classes.bg} ${classes.sans}`}>
      <SceneBackground
        imageUrl={epilogueArt?.url ?? gameState.encounterImageUrl}
        imageAlt={epilogueArt?.alt ?? gameState.encounterImageAlt}
        mode={gameMode}
      />
      <div className="relative z-10 mx-auto grid max-w-6xl gap-3 sm:gap-6 lg:grid-cols-[16rem_minmax(0,1fr)_14rem] lg:items-start xl:grid-cols-[18rem_minmax(0,1fr)_16rem]">
        <div className="flex flex-wrap items-center justify-between gap-2 lg:col-span-3 lg:grid lg:grid-cols-[16rem_minmax(0,1fr)_14rem] xl:grid-cols-[18rem_minmax(0,1fr)_16rem]">
          <div className={`flex items-stretch overflow-hidden rounded-sm lg:col-span-2 lg:w-full ${classes.hud}`}>
            <CoinIndicator
              coins={gameState.coins ?? 0}
              className={`${classes.text} flex-1 justify-center`}
              pillClassName=""
              iconClassName={classes.accent}
            />
            <span aria-hidden="true" className={`my-2 w-px shrink-0 ${classes.tick}`} />
            <HealthIndicator
              health={healthNow}
              maxHealth={healthMax}
              className={`${isHealthLow ? classes.critical : classes.text} flex-1 justify-center`}
              pillClassName=""
              iconClassName={isHealthLow ? classes.critical : classes.accent}
            />
            <span aria-hidden="true" className={`my-2 w-px shrink-0 ${classes.tick}`} />
            <ShopDrawer
              items={gameState.shop ?? []}
              coins={gameState.coins ?? 0}
              onPurchase={purchaseItem}
              className={`${classes.panel} ${classes.text}`}
              textClassName={classes.text}
              mutedTextClassName={classes.muted}
              buttonClassName={`${classes.hudControl} ${classes.text} flex-1 justify-center`}
              actionClassName={`${outlinedCta} ${classes.cta}`}
              cancelClassName={`${outlinedCta} ${classes.secondary}`}
              dividerClassName={classes.divider}
              successClassName={classes.success}
              errorClassName={classes.error}
            />
          </div>
          <div className="lg:col-start-3 lg:justify-self-end">
            <StartOverButton appearance="minimal" />
          </div>
        </div>

        <aside
          aria-label="Hero sheet"
          className="min-w-0 space-y-3 lg:col-start-1 lg:row-start-2 lg:sticky lg:top-4"
        >
          <section
            aria-label="Your hero"
            className={`min-w-0 rounded-sm p-4 ${classes.panel}`}
          >
            <p className={`text-[10px] font-medium uppercase tracking-[0.22em] ${classes.accent}`}>
              Your Hero
            </p>
            <p
              className={`mt-1.5 max-w-prose break-words text-sm leading-relaxed [overflow-wrap:anywhere] ${classes.modifier}`}
            >
              {gameState.characterDescription}
            </p>
          </section>
          <HeroSheet
            stats={gameState.stats}
            items={inventory}
            cardClassName={`${classes.panel} ${classes.text}`}
            textClassName={classes.text}
            mutedTextClassName={classes.muted}
            dividerClassName={classes.divider}
            theme={classes}
          />
        </aside>

        <aside
          aria-label="Flair and flourishes"
          className="order-3 min-w-0 lg:order-none lg:col-start-3 lg:row-start-2 lg:sticky lg:top-4"
        >
          <FlairPanel
            flair={flair}
            maxFlair={maxFlair}
            flairPerFlourish={flairPerFlourish}
            flourishes={flourishes}
            maxFlourishes={maxFlourishes}
            armed={isFlourishArmed}
            canSpend={canSpendFlourish}
            disabled={isSubmitting || isRateLimited}
            onToggleFlourish={() => setFlourishArmed((armed) => !armed)}
            theme={classes}
          />
        </aside>

        <div className="order-2 min-w-0 space-y-4 sm:space-y-6 lg:order-none lg:col-start-2 lg:row-start-2">
          <header className="min-w-0 motion-reduce:animate-none animate-fade-in">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div className="min-w-0 text-left">
                <p className={`text-[10px] font-medium uppercase tracking-[0.26em] ${classes.accent}`}>
                  The Descent
                </p>
                <h1
                  className={`mt-1 break-words text-2xl font-medium leading-tight tracking-tight sm:text-3xl ${classes.display} ${classes.text}`}
                >
                  {gameState.heroName}'s Adventure
                </h1>
              </div>
              <div className="text-right">
                <p className={`text-[10px] font-medium uppercase tracking-[0.18em] ${classes.modifier}`}>
                  Floor {gameState.currentFloor} of {gameState.maxFloors}
                </p>
                <div
                  aria-hidden="true"
                  className={`mt-2 h-1.5 w-28 overflow-hidden rounded-full sm:w-32 ${classes.progressTrack}`}
                >
                  <div
                    className={`h-full rounded-full transition-[width] duration-500 ease-out motion-reduce:transition-none ${classes.progressFill}`}
                    style={{
                      width: `${Math.min(
                        100,
                        Math.max(0, (gameState.currentFloor / floorCount) * 100)
                      )}%`,
                    }}
                  />
                </div>
              </div>
            </div>
          </header>

          <Card
            className={`min-w-0 rounded-sm motion-reduce:animate-none animate-fade-in ${classes.panel}`}
          >
            <CardContent className="p-5 sm:p-7">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-2.5">
                  <span
                    className={`text-[10px] font-medium uppercase tracking-[0.26em] ${classes.accent}`}
                  >
                    {isComplete ? "Journey's End" : `Floor ${gameState.currentFloor}`}
                  </span>
                  <span aria-hidden="true" className={`h-px w-8 shrink-0 ${classes.rule}`} />
                </div>
                {!isComplete && gameState.eventRarity && (
                  <RarityBadge rarity={gameState.eventRarity} className={classes.text} />
                )}
              </div>

              <h2
                className={`mt-3 break-words text-[1.75rem] font-medium leading-[1.15] sm:text-[2.125rem] ${classes.display} ${classes.text}`}
              >
                {isComplete
                  ? 'Epilogue'
                  : gameState.encounterType === 'combat'
                    ? 'Combat Encounter'
                    : 'Story Encounter'}
              </h2>

              <p className={`mt-5 max-w-prose break-words sm:mt-6 ${classes.narrative} ${classes.text}`}>
                {gameState.adventureText}
              </p>

              {!isComplete &&
                !gameState.encounterImageUrl &&
                gameState.encounterImageRequestUrl && (
                  <p className="mt-4 text-right">
                    <a
                      href={gameState.encounterImageRequestUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={`text-xs underline underline-offset-2 transition-opacity [@media(hover:hover)]:hover:opacity-70 ${classes.muted}`}
                    >
                      No art for this scene yet — request it
                    </a>
                  </p>
                )}
            </CardContent>
          </Card>

          <Card
            className={`min-w-0 rounded-sm motion-reduce:animate-none animate-fade-in ${classes.panel}`}
          >
            <CardContent className="space-y-5 p-5 sm:p-7">
              {isRateLimited && (
                <div
                  role="status"
                  className={`rounded-sm border px-4 py-3 text-xs tracking-wide ${classes.notice}`}
                >
                  Too many requests. Try again in {rateLimitSeconds}s.
                </div>
              )}

              {isComplete ? (
                <div className="space-y-7 py-2 text-center">
                  <div aria-hidden="true" className="flex items-center justify-center gap-3">
                    <span className={`h-px w-10 ${classes.rule}`} />
                    <Sparkles strokeWidth={1.5} className={`h-4 w-4 ${classes.accent}`} />
                    <span className={`h-px w-10 ${classes.rule}`} />
                  </div>

                  <div className="space-y-2">
                    <p
                      className={`text-[10px] font-medium uppercase tracking-[0.26em] ${classes.accent}`}
                    >
                      The Tale Is Told
                    </p>
                    <h3
                      className={`text-3xl font-medium leading-tight sm:text-4xl ${classes.display} ${classes.text}`}
                    >
                      Adventure Complete!
                    </h3>
                    {epilogueTitle && (
                      <p
                        data-testid="epilogue-title"
                        className={`text-base ${classes.display} ${classes.accent}`}
                      >
                        {epilogueTitle}
                      </p>
                    )}
                  </div>

                  <p
                    className={`mx-auto max-w-prose text-balance ${classes.narrative} ${classes.text}`}
                  >
                    {completionSummary}
                  </p>

                  <dl className="mx-auto grid max-w-md grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-5">
                    {summary.map(({ label, value }) => (
                      <div key={label} className="min-w-0">
                        <dt
                          className={`text-[10px] font-medium uppercase tracking-[0.2em] ${classes.muted}`}
                        >
                          {label}
                        </dt>
                        <dd
                          className={`mt-1 break-words text-xl leading-tight tabular-nums ${classes.display} ${classes.text}`}
                        >
                          {value}
                        </dd>
                      </div>
                    ))}
                  </dl>

                  <div aria-hidden="true" className={`mx-auto h-px w-16 ${classes.rule}`} />

                  <Button onClick={startOver} className={ctaClassName}>
                    Begin New Adventure
                    <ArrowRight aria-hidden="true" strokeWidth={1.75} className="ml-2 h-3.5 w-3.5" />
                  </Button>
                </div>
              ) : gameState.encounterResolved ? (
                <div className="space-y-5">
                  <div
                    className={`rounded-sm border p-4 sm:p-5 ${
                      gameState.lastOutcomeSuccess ? classes.success : classes.setback
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className={`text-lg font-medium ${classes.display}`}>
                        {gameState.lastOutcomeSuccess ? 'Success' : 'Setback'}
                      </h3>
                      {gameState.lastRoll && (
                        <RollIndicator roll={gameState.lastRoll} />
                      )}
                    </div>
                    <p className="mt-2 break-words leading-relaxed">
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
                      aria-busy={isSubmitting || undefined}
                      className={ctaClassName}
                    >
                      {isSubmitting && (
                        <LoaderCircle
                          aria-hidden="true"
                          strokeWidth={2}
                          className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none"
                        />
                      )}
                      {isSubmitting
                        ? 'Loading...'
                        : isLastFloor
                          ? 'Finish Adventure'
                          : 'Continue to Next Floor'}
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="space-y-5">
                  <span role="status" className="sr-only">
                    {isSubmitting ? 'Resolving your action…' : ''}
                  </span>

                  {isFlourishArmed && (
                    <p
                      role="status"
                      className={`rounded-sm border px-3 py-2 text-[11px] font-medium uppercase tracking-[0.14em] ${classes.notice}`}
                    >
                      Flourish armed — this action rolls 2d20 and keeps the best.
                    </p>
                  )}

                  {hasOptions && (
                    <div className="space-y-3">
                      <div className="flex items-center gap-3">
                        <h3
                          className={`text-[10px] font-medium uppercase tracking-[0.22em] ${classes.muted}`}
                        >
                          Suggested actions:
                        </h3>
                        <span aria-hidden="true" className={`h-0 flex-1 border-t ${classes.divider}`} />
                      </div>
                      <div
                        data-testid="action-grid"
                        className={`grid gap-2.5 ${actionGridClassName(options.length)}`}
                      >
                        {options.map((option, index) => {
                          const optionStat = gameState.optionStats?.[index] ?? null;
                          const isPending = pendingOption === index;

                          return (
                            <Button
                              key={index}
                              variant="outline"
                              onClick={() => void submitChoice(option, index)}
                              disabled={isSubmitting || isRateLimited}
                              aria-busy={isPending || undefined}
                              className={`${classes.action} flex h-full min-w-0 w-full flex-col items-start justify-between gap-3 whitespace-normal rounded-sm px-4 py-3.5 text-left text-sm leading-relaxed shadow-none [overflow-wrap:anywhere] ${
                                isPending ? 'disabled:!opacity-100' : 'disabled:opacity-45'
                              }`}
                            >
                              <span className={`min-w-0 w-full [overflow-wrap:anywhere] ${classes.text}`}>
                                {option}
                              </span>
                              {isPending ? (
                                <span
                                  className={`mt-auto inline-flex items-center gap-1.5 text-[10px] font-medium uppercase leading-tight tracking-[0.16em] ${classes.meta}`}
                                >
                                  <LoaderCircle
                                    aria-hidden="true"
                                    strokeWidth={2}
                                    className="h-3 w-3 animate-spin motion-reduce:animate-none"
                                  />
                                  Resolving…
                                </span>
                              ) : optionStat ? (
                                <StatBadge
                                  stat={optionStat}
                                  className={`mt-auto ${classes.meta}`}
                                />
                              ) : null}
                            </Button>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  <div
                    className={`min-w-0 space-y-2.5 ${
                      hasOptions ? `border-t pt-5 ${classes.divider}` : ''
                    }`}
                  >
                    <h3
                      className={`text-[10px] font-medium uppercase tracking-[0.22em] ${classes.muted}`}
                    >
                      {hasOptions ? 'Describe your own action:' : 'What do you do?'}
                    </h3>
                    <div className="flex gap-2">
                      <ItemAutocompleteInput
                        value={textInput}
                        onChange={setTextInput}
                        onSubmit={handleTextSubmit}
                        items={inventory}
                        placeholder={
                          hasOptions
                            ? 'Describe something else you want to try...'
                            : 'Describe your action...'
                        }
                        disabled={isSubmitting || isRateLimited}
                        className={`h-11 min-w-0 flex-1 rounded-sm border ${classes.field}`}
                        popupClassName={classes.popup}
                        popupActiveClassName={classes.popupActive}
                      />
                      <Button
                        onClick={handleTextSubmit}
                        disabled={!textInput.trim() || isSubmitting || isRateLimited}
                        aria-busy={isSubmitting || undefined}
                        className={`${outlinedCta} h-11 shrink-0 rounded-sm px-5 text-[11px] font-medium uppercase tracking-[0.16em] ${classes.cta}`}
                      >
                        {isSubmitting && (
                          <LoaderCircle
                            aria-hidden="true"
                            strokeWidth={2}
                            className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none"
                          />
                        )}
                        {isRateLimited ? 'Please wait...' : isSubmitting ? 'Resolving...' : isFlourishArmed ? 'Act with Flair' : 'Act'}
                      </Button>
                    </div>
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
