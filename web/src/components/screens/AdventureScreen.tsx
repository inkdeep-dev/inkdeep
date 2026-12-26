import React, { useEffect, useRef, useState } from 'react';
import { ArrowRight, Dices, LoaderCircle, Sparkles } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import { useGame } from '../../contexts/GameContext';
import { ByokPanel } from '../ByokPanel';
import { CoinIndicator } from '../CoinIndicator';
import { FlairPanel } from '../FlairPanel';
import { HealthIndicator } from '../HealthIndicator';
import { ItemAutocompleteInput } from '../ItemAutocompleteInput';
import { RollIndicator } from '../RollIndicator';
import { RerollIndicator } from '../RerollIndicator';
import { RarityBadge } from '../RarityBadge';
import { ShopDrawer } from '../ShopDrawer';
import { StatBadge } from '../StatBadge';
import { StartOverButton } from '../StartOverButton';
import { RepoLink } from '../RepoLink';
import { HeroSheet } from '../HeroSheet';
import { SceneBackground } from '../SceneBackground';
import { staticScreenArt } from '../../utils/staticScreenArt';
import { flairTitle } from '../../utils/flair';
import { gameTheme } from '../../theme/gameTheme';
import { useValueDelta } from '../../hooks/useValueDelta';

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

/** Timing shared by the staged roll and outcome reveal. */
export const REVEAL_STEP_MS = 300;
const FINAL_REVEAL_STEP = 3;

const prefersReducedMotion = () =>
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches;

interface FloatingDeltaProps {
  delta: number | null;
  pulseKey: number;
  className?: string;
  testId: string;
}

/**
 * The floating receipt for a resource change.
 *
 * It is decorative: the indicator next to it already carries the real value and
 * an accessible label. Reduced-motion users get no floating copy.
 */
const FloatingDelta: React.FC<FloatingDeltaProps> = ({
  delta,
  pulseKey,
  className = '',
  testId,
}) => {
  if (delta === null) return null;
  return (
    <span
      key={pulseKey}
      aria-hidden="true"
      data-testid={testId}
      className={`resource-delta pointer-events-none absolute left-1/2 top-0 z-10 text-xs font-semibold tabular-nums ${className}`.trim()}
    >
      {delta > 0 ? `+${delta}` : `−${Math.abs(delta)}`}
    </span>
  );
};

interface ScreenPoint {
  x: number;
  y: number;
}

/** Top-left point that centres the 20px spark glyph on a rect's middle. */
const sparkPoint = (rect: DOMRect): ScreenPoint => ({
  x: rect.left + rect.width / 2 - 10,
  y: rect.top + rect.height / 2 - 10,
});

export const AdventureScreen: React.FC = () => {
  const {
    gameState,
    gameMode,
    makeChoice,
    nextFloor,
    rerollCheck,
    purchaseItem,
    useItem,
    startOver,
    rateLimitedUntil,
    quotaNotice,
    byok,
  } = useGame();
  const [textInput, setTextInput] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRerolling, setIsRerolling] = useState(false);
  // A Flourish is readied in the right rail, then spent by the next action.
  const [flourishArmed, setFlourishArmed] = useState(false);
  // Which suggestion, if any, is currently being resolved. The custom action
  // leaves this null and reports progress through the Act button instead.
  const [pendingOption, setPendingOption] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const healthFeedback = useValueDelta(gameState?.health);
  const coinFeedback = useValueDelta(gameState?.coins);
  const flairFeedback = useValueDelta(gameState?.flair);
  const flourishFeedback = useValueDelta(gameState?.flourishes);
  // Spending a reroll plays briefly: the HUD budget pulses with a floating −1
  // and a spark flies from the counter to the reroll action.
  const [rerollPulse, setRerollPulse] = useState(false);
  const [rerollSpark, setRerollSpark] = useState<{
    id: number;
    from: ScreenPoint;
    mid: ScreenPoint;
    to: ScreenPoint;
  } | null>(null);
  const rerollIndicatorRef = useRef<HTMLDivElement | null>(null);
  const rerollButtonRef = useRef<HTMLButtonElement | null>(null);
  const rerollSparkTarget = useRef<{ from: ScreenPoint; to: ScreenPoint } | null>(null);
  const rerollSparkId = useRef(0);
  const rerollPulseTimer = useRef<number | null>(null);
  const rerollSparkTimer = useRef<number | null>(null);

  const resolutionKey = gameState && !gameState.isGameComplete && gameState.encounterResolved
    ? [
        gameState.currentFloor,
        gameState.currentRerolls,
        gameState.lastOutcome ?? '',
        gameState.lastRoll?.die ?? '',
        gameState.lastRoll?.modifier ?? '',
        gameState.lastRoll?.total ?? '',
        gameState.rerolledFrom?.die ?? '',
      ].join('|')
    : null;
  const hasRoll = Boolean(gameState?.lastRoll);
  const [reveal, setReveal] = useState<{ key: string | null; step: number }>(() => ({
    key: resolutionKey,
    step: FINAL_REVEAL_STEP,
  }));
  if (reveal.key !== resolutionKey) {
    const skip = resolutionKey === null || !hasRoll || prefersReducedMotion();
    setReveal({ key: resolutionKey, step: skip ? FINAL_REVEAL_STEP : 0 });
  }
  const revealing =
    resolutionKey !== null &&
    reveal.key === resolutionKey &&
    reveal.step < FINAL_REVEAL_STEP;

  useEffect(() => {
    if (!revealing) return;
    const timer = window.setTimeout(() => {
      setReveal((current) =>
        current.key === resolutionKey && current.step < FINAL_REVEAL_STEP
          ? { key: current.key, step: current.step + 1 }
          : current
      );
    }, REVEAL_STEP_MS);
    return () => window.clearTimeout(timer);
  }, [revealing, resolutionKey, reveal.step]);

  useEffect(() => {
    if (!revealing) return;
    const skip = () =>
      setReveal((current) =>
        current.key === resolutionKey
          ? { key: current.key, step: FINAL_REVEAL_STEP }
          : current
      );
    const handleKeyDown = (event: KeyboardEvent) => {
      if (!event.repeat) skip();
    };
    window.addEventListener('click', skip);
    window.addEventListener('pointerdown', skip);
    window.addEventListener('touchstart', skip);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('click', skip);
      window.removeEventListener('pointerdown', skip);
      window.removeEventListener('touchstart', skip);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [revealing, resolutionKey]);

  const rateLimitSeconds = typeof rateLimitedUntil === 'number'
    ? Math.max(0, Math.ceil((rateLimitedUntil - now) / 1000))
    : 0;
  const isRateLimited = rateLimitSeconds > 0;
  const isBlocked = isRateLimited || Boolean(quotaNotice);

  useEffect(() => {
    if (!isRateLimited) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isRateLimited]);

  useEffect(
    () => () => {
      if (rerollPulseTimer.current !== null) window.clearTimeout(rerollPulseTimer.current);
      if (rerollSparkTimer.current !== null) window.clearTimeout(rerollSparkTimer.current);
    },
    []
  );

  if (!gameState) {
    return null;
  }

  const classes = gameTheme(gameMode);
  const boundaryLabels = gameState.boundaries
    ? {
        tone:
          gameState.boundaries.tone === 'family-friendly'
            ? 'Family-friendly'
            : gameState.boundaries.tone === 'dark'
              ? 'Dark'
              : 'Standard',
        optOuts: gameState.boundaries.optOuts.map((optOut) =>
          optOut === 'graphic-violence'
            ? 'graphic violence'
            : optOut
        ),
        custom: gameState.boundaries.custom,
      }
    : null;
  const outcomeVisible =
    resolutionKey === null ||
    (reveal.key === resolutionKey && reveal.step >= FINAL_REVEAL_STEP);
  const rollRevealStep = revealing ? Math.min(reveal.step, 2) : undefined;
  const outcomeAnnouncement =
    outcomeVisible && resolutionKey !== null
      ? `${gameState.lastOutcomeSuccess ? 'Success' : 'Setback'}. ${
          gameState.lastOutcome ?? ''
        }${
          typeof gameState.lastDamage === 'number' && gameState.lastDamage > 0
            ? ` Lost ${gameState.lastDamage} health.`
            : ''
        }`
      : '';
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
  // Below lg the single-column panels cover almost all of the viewport, so the
  // header frames the art inline instead of relying on the fixed backdrop.
  const sceneImageUrl = epilogueArt?.url ?? gameState.encounterImageUrl;
  const sceneImageAlt = epilogueArt?.alt ?? gameState.encounterImageAlt;

  const healthDelta = healthFeedback.delta;
  const coinDelta = coinFeedback.delta;
  const flairGain =
    flairFeedback.delta !== null && flairFeedback.delta > 0
      ? flairFeedback.delta
      : null;
  const newFlourishIndex =
    flourishFeedback.delta !== null && flourishFeedback.delta > 0
      ? Math.max(0, Math.floor(flourishFeedback.previous ?? 0))
      : null;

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
    if (!trimmed || isSubmitting || isBlocked || gameState.encounterResolved) return;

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
    if (isSubmitting || isBlocked) return;
    setIsSubmitting(true);
    try {
      await nextFloor();
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReroll = async () => {
    if (isRerolling || isSubmitting || isBlocked || !gameState.canReroll) return;

    // Capture where the spark should travel before the response removes the
    // button on a successful reroll.
    const from = rerollIndicatorRef.current?.getBoundingClientRect();
    const to = rerollButtonRef.current?.getBoundingClientRect();
    rerollSparkTarget.current =
      from && to ? { from: sparkPoint(from), to: sparkPoint(to) } : null;

    setIsRerolling(true);
    try {
      const spent = await rerollCheck();
      if (!spent) return;

      setRerollPulse(true);
      const target = rerollSparkTarget.current;
      const reduceMotion =
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (target && !reduceMotion) {
        rerollSparkId.current += 1;
        setRerollSpark({
          id: rerollSparkId.current,
          from: target.from,
          mid: {
            x: (target.from.x + target.to.x) / 2,
            y: Math.min(target.from.y, target.to.y) - 34,
          },
          to: target.to,
        });
      }

      if (rerollPulseTimer.current !== null) window.clearTimeout(rerollPulseTimer.current);
      if (rerollSparkTimer.current !== null) window.clearTimeout(rerollSparkTimer.current);
      rerollPulseTimer.current = window.setTimeout(() => setRerollPulse(false), 750);
      rerollSparkTimer.current = window.setTimeout(() => setRerollSpark(null), 950);
    } finally {
      setIsRerolling(false);
    }
  };

  const rerollsLeft = Math.max(0, gameState.maxRerolls - gameState.currentRerolls);

  const outlinedCta =
    'border bg-transparent transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none disabled:opacity-40';

  const ctaClassName =
    `${outlinedCta} h-auto rounded-sm px-8 py-3 text-[11px] font-medium uppercase tracking-[0.16em] ${classes.cta}`;

  return (
    <div className={`relative isolate min-h-screen p-4 sm:p-6 ${classes.bg} ${classes.sans}`}>
      <SceneBackground
        imageUrl={sceneImageUrl}
        imageAlt={sceneImageAlt}
        mode={gameMode}
        className="hidden lg:block"
      />
      <div className="relative z-10 mx-auto grid max-w-6xl gap-3 sm:gap-6 lg:grid-cols-[16rem_minmax(0,1fr)_14rem] lg:items-start xl:grid-cols-[18rem_minmax(0,1fr)_16rem]">
        <div className="flex flex-wrap items-center justify-between gap-2 lg:col-span-3 lg:grid lg:grid-cols-[16rem_minmax(0,1fr)_14rem] xl:grid-cols-[18rem_minmax(0,1fr)_16rem]">
          <div className={`flex items-stretch overflow-hidden rounded-sm lg:col-span-2 lg:w-full ${classes.hud}`}>
            <div
              key={`coin-${coinFeedback.pulseKey}`}
              className={`relative flex flex-1 items-stretch ${
                coinDelta !== null ? 'resource-pulse' : ''
              }`.trim()}
            >
              <CoinIndicator
                coins={gameState.coins ?? 0}
                className={`${classes.text} flex-1 justify-center`}
                pillClassName=""
                iconClassName={classes.accent}
              />
              <FloatingDelta
                delta={coinDelta}
                pulseKey={coinFeedback.pulseKey}
                className={
                  coinDelta !== null && coinDelta < 0
                    ? classes.muted
                    : classes.accent
                }
                testId="coin-delta"
              />
            </div>
            <span aria-hidden="true" className={`my-2 w-px shrink-0 ${classes.tick}`} />
            <div
              key={`health-${healthFeedback.pulseKey}`}
              className={`relative flex flex-1 items-stretch ${
                healthDelta !== null ? 'resource-pulse' : ''
              }`.trim()}
            >
              <HealthIndicator
                health={healthNow}
                maxHealth={healthMax}
                lastDamage={gameState.encounterResolved ? gameState.lastDamage : null}
                className={`${isHealthLow ? classes.critical : classes.text} flex-1 justify-center`}
                pillClassName=""
                iconClassName={isHealthLow ? classes.critical : classes.accent}
              />
              <FloatingDelta
                delta={healthDelta}
                pulseKey={healthFeedback.pulseKey}
                className={
                  healthDelta !== null && healthDelta < 0
                    ? classes.critical
                    : classes.text
                }
                testId="health-delta"
              />
            </div>
            <span aria-hidden="true" className={`my-2 w-px shrink-0 ${classes.tick}`} />
            <div
              ref={rerollIndicatorRef}
              className={`relative flex flex-1 items-stretch ${
                rerollPulse ? 'reroll-budget-spent' : ''
              }`.trim()}
            >
              <RerollIndicator
                remaining={rerollsLeft}
                max={gameState.maxRerolls}
                className={`${classes.text} flex-1 justify-center`}
                pillClassName=""
                iconClassName={classes.accent}
              />
              {rerollPulse && (
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute left-1/2 top-0 -ml-2"
                >
                  <span
                    data-testid="reroll-minus-one"
                    className={`reroll-minus-one block text-xs font-semibold tabular-nums ${classes.accent}`}
                  >
                    −1
                  </span>
                </span>
              )}
            </div>
            <span aria-hidden="true" className={`my-2 w-px shrink-0 ${classes.tick}`} />
            <ShopDrawer
              items={gameState.shop ?? []}
              coins={gameState.coins ?? 0}
              onPurchase={purchaseItem}
              disabled={isComplete || Boolean(gameState.isGameOver)}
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
          <div className="flex flex-wrap items-center justify-end gap-x-4 gap-y-1 lg:col-start-3 lg:justify-self-end">
            <RepoLink theme={classes} className="text-[11px]" />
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
            {boundaryLabels &&
              (gameState.boundaries?.tone !== 'standard' ||
                boundaryLabels.optOuts.length > 0 ||
                boundaryLabels.custom) && (
                <p
                  data-testid="content-boundaries"
                  className={`mt-2 break-words text-[11px] leading-relaxed ${classes.muted}`}
                >
                  Tone: {boundaryLabels.tone}
                  {boundaryLabels.optOuts.length > 0 &&
                    ` · Avoiding: ${boundaryLabels.optOuts.join(', ')}`}
                  {boundaryLabels.custom && ` · Note: ${boundaryLabels.custom}`}
                </p>
              )}
          </section>
          <HeroSheet
            stats={gameState.stats}
            items={inventory}
            cardClassName={`${classes.panel} ${classes.text}`}
            textClassName={classes.text}
            mutedTextClassName={classes.muted}
            dividerClassName={classes.divider}
            theme={classes}
            onUseItem={useItem}
            canUseItems={
              !isComplete &&
              !gameState.isGameOver &&
              !isSubmitting &&
              !isRerolling &&
              !isBlocked
            }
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
            disabled={isSubmitting || isBlocked}
            onToggleFlourish={() => setFlourishArmed((armed) => !armed)}
            theme={classes}
            flairGain={flairGain}
            flairPulseKey={flairFeedback.pulseKey}
            newFlourishIndex={newFlourishIndex}
            flourishPulseKey={flourishFeedback.pulseKey}
          />
        </aside>

        <div className="order-2 min-w-0 space-y-4 sm:space-y-6 lg:order-none lg:col-start-2 lg:row-start-2">
          <header
            className={`relative min-w-0 overflow-hidden rounded-sm border motion-reduce:animate-none animate-fade-in lg:border-0 ${classes.divider}`}
          >
            <SceneBackground
              imageUrl={sceneImageUrl}
              imageAlt={sceneImageAlt}
              mode={gameMode}
              variant="inline"
              className="lg:hidden"
            />
            <div className="relative z-10 flex flex-wrap items-end justify-between gap-3 p-4 sm:p-5 lg:p-0">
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

              {quotaNotice?.recoverable && (quotaNotice.scope === 'provider' || !byok) && (
                <ByokPanel theme={classes} defaultOpen />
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
                  <span
                    role="status"
                    data-testid="outcome-announcement"
                    className="sr-only"
                  >
                    {outcomeAnnouncement}
                  </span>
                  <div
                    className={`rounded-sm border p-4 sm:p-5 ${
                      gameState.lastOutcomeSuccess ? classes.success : classes.setback
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
                      {outcomeVisible && (
                        <h3 className={`text-lg font-medium ${classes.display}`}>
                          {gameState.lastOutcomeSuccess ? 'Success' : 'Setback'}
                        </h3>
                      )}
                      <div className="flex flex-wrap items-center justify-end gap-2.5">
                        {gameState.lastRoll && (
                          <RollIndicator
                            roll={gameState.lastRoll}
                            rerolledFrom={gameState.rerolledFrom}
                            revealStep={rollRevealStep}
                          />
                        )}
                        {outcomeVisible && gameState.canReroll && (
                          <Button
                            ref={rerollButtonRef}
                            variant="outline"
                            onClick={handleReroll}
                            disabled={isSubmitting || isRerolling || isBlocked}
                            aria-busy={isRerolling || undefined}
                            aria-label={`Reroll this check. ${rerollsLeft} reroll${
                              rerollsLeft === 1 ? '' : 's'
                            } remaining.`}
                            data-testid="reroll-check-button"
                            className={`group h-auto shrink-0 rounded-sm px-3.5 py-2.5 text-left shadow-none active:scale-[0.98] ${classes.reroll}`}
                          >
                            {isRerolling ? (
                              <LoaderCircle
                                aria-hidden="true"
                                strokeWidth={2}
                                className="h-4 w-4 shrink-0 animate-spin motion-reduce:animate-none"
                              />
                            ) : (
                              <Dices
                                aria-hidden="true"
                                strokeWidth={1.75}
                                className="h-4 w-4 shrink-0 transition-transform duration-300 ease-out motion-reduce:transition-none [@media(hover:hover)]:group-hover:-rotate-12 group-active:rotate-180"
                              />
                            )}
                            <span className="flex flex-col leading-none">
                              <span className="text-[9px] font-medium uppercase tracking-[0.18em] opacity-80">
                                Second chance
                              </span>
                              <span className="mt-1 whitespace-nowrap text-[11px] font-semibold uppercase tracking-[0.12em]">
                                {isRerolling ? 'Rerolling…' : 'Reroll this check'}
                              </span>
                            </span>
                          </Button>
                        )}
                      </div>
                    </div>
                    {outcomeVisible && (
                      <>
                        <p className="mt-2 break-words leading-relaxed">
                          {gameState.lastOutcome}
                        </p>
                        {typeof gameState.lastDamage === 'number' && gameState.lastDamage > 0 && (
                          <p className={`mt-2 text-sm font-medium ${classes.damage}`}>
                            Lost {gameState.lastDamage} health.
                          </p>
                        )}
                        {gameState.canReroll && (
                          <p className={`mt-2 text-[11px] leading-relaxed ${classes.muted}`}>
                            Roll this check again with the d20. The new result stands.
                          </p>
                        )}
                      </>
                    )}
                  </div>
                  {outcomeVisible && !gameState.isGameOver && (
                    <div className="text-center">
                      <Button
                        onClick={handleNextFloor}
                        disabled={isSubmitting || isRerolling || isBlocked}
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
                  )}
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
                              disabled={isSubmitting || isBlocked}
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
                        ariaLabel={hasOptions ? 'Describe your own action' : 'What do you do?'}
                        placeholder={
                          hasOptions
                            ? 'Describe something else you want to try...'
                            : 'Describe your action...'
                        }
                        disabled={isSubmitting || isBlocked}
                        className={`h-11 min-w-0 flex-1 rounded-sm border ${classes.field}`}
                        popupClassName={classes.popup}
                        popupActiveClassName={classes.popupActive}
                      />
                      <Button
                        onClick={handleTextSubmit}
                        disabled={!textInput.trim() || isSubmitting || isBlocked}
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
                        {isRateLimited ? 'Please wait...' : quotaNotice ? 'Limit reached' : isSubmitting ? 'Resolving...' : isFlourishArmed ? 'Act with Flair' : 'Act'}
                      </Button>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {rerollSpark && (
        <span
          key={rerollSpark.id}
          aria-hidden="true"
          data-testid="reroll-spark"
          className="reroll-spark-flight pointer-events-none fixed left-0 top-0 z-50"
          style={
            {
              '--spark-from-x': `${rerollSpark.from.x}px`,
              '--spark-from-y': `${rerollSpark.from.y}px`,
              '--spark-mid-x': `${rerollSpark.mid.x}px`,
              '--spark-mid-y': `${rerollSpark.mid.y}px`,
              '--spark-to-x': `${rerollSpark.to.x}px`,
              '--spark-to-y': `${rerollSpark.to.y}px`,
            } as React.CSSProperties
          }
        >
          <Sparkles
            strokeWidth={2}
            className={`h-5 w-5 drop-shadow-[0_0_6px_currentColor] ${classes.accent}`}
          />
        </span>
      )}
    </div>
  );
};
