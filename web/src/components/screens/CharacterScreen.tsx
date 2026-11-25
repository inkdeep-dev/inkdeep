import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  Axe,
  Crosshair,
  Music2,
  Shield,
  Sparkles,
  Sun,
  Swords,
  VenetianMask,
  type LucideIcon,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useGame } from '../../contexts/GameContext';
import { StartOverButton } from '../StartOverButton';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { formatModifier } from '../../utils/rolls';
import { readStats, statDescription, statLabel, statModifier } from '../../utils/stats';
import { gameTheme } from '../../theme/gameTheme';

/**
 * The API describes an archetype as `Name: blurb`.
 *
 * The card uses the name as its title, so the body does not repeat it. Anything
 * without a short prefix falls back to a numbered title rather than guessing.
 */
const splitHeroDescription = (
  description: string,
  index: number,
): { title: string; body: string } => {
  const separator = description.indexOf(':');
  if (separator > 0 && separator <= 24) {
    const title = description.slice(0, separator).trim();
    const body = description.slice(separator + 1).trim();
    if (title && body) return { title, body };
  }
  return { title: `Hero ${index + 1}`, body: description.trim() };
};

/**
 * A one-line role cue makes each archetype readable at a glance. Known names
 * come from the fixed archetype pool; anything else falls back to the hero's
 * strongest ability so generated or legacy text still gets a sensible label.
 */
const ARCHETYPE_DESCRIPTORS: Record<string, string> = {
  rogue: 'Shadow Infiltrator',
  sellsword: 'Frontline Fighter',
  knight: 'Armored Vanguard',
  ranger: 'Wild Tracker',
  cleric: 'Holy Warrior',
  wizard: 'Arcane Scholar',
  barbarian: 'Mountain Brute',
  bard: 'Silver Tongue',
};

/**
 * A class sigil says what the hero does before the descriptor is read. The
 * eight fixed archetypes get a distinct mark; generated names fall back to a
 * serif monogram so the badge never becomes a meaningless icon.
 */
const ARCHETYPE_SIGILS: Record<string, LucideIcon> = {
  rogue: VenetianMask,
  sellsword: Swords,
  knight: Shield,
  ranger: Crosshair,
  cleric: Sun,
  wizard: Sparkles,
  barbarian: Axe,
  bard: Music2,
};

const STAT_DESCRIPTORS: Record<string, string> = {
  strength: 'Frontline Fighter',
  dexterity: 'Swift Skirmisher',
  constitution: 'Unyielding Bulwark',
  intelligence: 'Arcane Scholar',
  wisdom: 'Divine Seeker',
  charisma: 'Silver Tongue',
};

const heroDescriptor = (title: string, highestStat?: string): string => {
  const known = ARCHETYPE_DESCRIPTORS[title.trim().toLowerCase()];
  if (known) return known;
  return (highestStat && STAT_DESCRIPTORS[highestStat]) || 'Wandering Adventurer';
};

export const CharacterScreen: React.FC = () => {
  const { gameState, gameMode, selectCharacter, rerollCharacters, rateLimitedUntil } = useGame();
  const [now, setNow] = useState(() => Date.now());
  const [pendingIndex, setPendingIndex] = useState<number | null>(null);

  const rateLimitSeconds = typeof rateLimitedUntil === 'number'
    ? Math.max(0, Math.ceil((rateLimitedUntil - now) / 1000))
    : 0;
  const isRateLimited = rateLimitSeconds > 0;

  useEffect(() => {
    if (!isRateLimited) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [isRateLimited]);

  if (!gameState || !gameState.characters) {
    return null;
  }

  const classes = gameTheme(gameMode);
  const canReroll = gameState.currentRerolls < gameState.maxRerolls;
  const rerollsLeft = gameState.maxRerolls - gameState.currentRerolls;
  const isSubmitting = pendingIndex !== null;

  // The loading screen replaces these cards on the next render, so this guard
  // only exists to stop a rapid second activation before that happens.
  const chooseHero = (index: number) => {
    if (isSubmitting || isRateLimited) return;
    setPendingIndex(index);
    void selectCharacter(index);
  };

  return (
    <div
      className={`relative isolate min-h-screen p-4 sm:p-6 ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="character" mode={gameMode} />
      {/* A screen-local scrim deepens the edges and adds a faint warm centre
          without hiding the hall's architecture. */}
      <div
        aria-hidden="true"
        className={`pointer-events-none fixed inset-0 -z-10 ${classes.scrim}`}
      />
      <div className={`relative z-10 mx-auto max-w-6xl pb-12 ${classes.text}`}>
        <header className="mx-auto mt-1 max-w-2xl text-center motion-reduce:animate-none animate-fade-in sm:mt-2">
          <div className="flex items-center justify-between gap-3">
            <p className={`text-[11px] font-medium uppercase tracking-[0.32em] ${classes.accent}`}>
              Hero Selection
            </p>
            <StartOverButton appearance="minimal" />
          </div>
          <h1 className={`mt-3 text-4xl font-medium leading-tight tracking-tight sm:text-5xl md:text-6xl ${classes.display}`}>
            Choose Your Hero
          </h1>
          <p className={`mt-3 text-sm leading-relaxed sm:text-base ${classes.muted}`}>
            Who will {gameState.heroName} become in this adventure?
          </p>
        </header>

        {/* The dungeon premise is fixed for every run. */}
        <section aria-labelledby="dungeon-premise" className="mx-auto mt-6 max-w-xl text-center sm:mt-7">
          <span aria-hidden="true" className={`mx-auto block h-px w-10 ${classes.rule}`} />
          <h2
            id="dungeon-premise"
            className={`mt-4 text-[11px] font-medium uppercase tracking-[0.28em] ${classes.accent}`}
          >
            The Dungeon
          </h2>
          <p className={`mt-3 break-words text-base italic leading-relaxed sm:text-lg ${classes.muted} ${classes.display}`}>
            {gameState.scenarioDescription}
          </p>
        </section>

        {isRateLimited && (
          <div
            role="status"
            className={`mx-auto mt-6 max-w-xl border-y px-4 py-3 text-center text-xs tracking-wide ${classes.notice}`}
          >
            Too many requests. Try again in {rateLimitSeconds}s.
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-center gap-x-4 gap-y-2">
          <Button
            onClick={rerollCharacters}
            disabled={!canReroll || isRateLimited || isSubmitting}
            variant="outline"
            className={`h-9 rounded-sm px-4 text-[11px] font-medium uppercase tracking-[0.16em] transition-colors duration-200 disabled:opacity-40 ${classes.secondary}`}
          >
            Reroll Characters
          </Button>
          <span className={`text-xs ${classes.muted}`}>
            {rerollsLeft} reroll{rerollsLeft !== 1 ? 's' : ''} remaining
          </span>
        </div>

        <div className="mt-7 grid items-stretch gap-5 md:grid-cols-3 lg:gap-6 xl:gap-7">
          {gameState.characters.map((character, index) => {
            const optionStats = gameState.characterStats?.[index];
            const { title, body } = splitHeroDescription(character, index);
            const entries = optionStats ? readStats(optionStats) : [];
            const highest = entries.length > 0
              ? Math.max(...entries.map((entry) => entry.value))
              : 0;
            const highestIsUnique =
              entries.filter((entry) => entry.value === highest).length === 1;
            const strongest = entries.reduce<{ stat: string; value: number } | null>(
              (best, entry) => (!best || entry.value > best.value ? entry : best),
              null,
            );
            const descriptor = heroDescriptor(title, strongest?.stat);
            const Sigil = ARCHETYPE_SIGILS[title.trim().toLowerCase()];

            return (
              <article
                key={index}
                className={`group/card flex min-w-0 flex-col rounded-sm p-5 motion-reduce:animate-none animate-fade-in lg:p-6 xl:p-7 ${classes.card}`}
                style={{ animationDelay: `${index * 0.15}s` }}
              >
                <header className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className={`text-[11px] font-medium uppercase tracking-[0.26em] ${classes.accent}`}>
                      {String(index + 1).padStart(2, '0')}
                    </p>
                    <h2 className={`mt-2 break-words text-4xl font-medium leading-none md:text-[26px] lg:text-4xl ${classes.display}`}>
                      {title}
                    </h2>
                    <p className={`mt-2 text-[10px] font-medium uppercase tracking-[0.18em] ${classes.muted}`}>
                      {descriptor}
                    </p>
                  </div>
                  <span
                    aria-hidden="true"
                    className={`mt-0.5 flex h-9 w-9 shrink-0 rotate-45 items-center justify-center border ${classes.sigil}`}
                  >
                    {Sigil ? (
                      <Sigil
                        aria-hidden="true"
                        strokeWidth={1.75}
                        className={`h-4 w-4 -rotate-45 ${classes.mark}`}
                      />
                    ) : (
                      <span className={`-rotate-45 text-xs leading-none ${classes.display} ${classes.mark}`}>
                        {title.charAt(0)}
                      </span>
                    )}
                  </span>
                </header>

                <p className={`mt-2.5 flex-1 break-words text-sm leading-relaxed ${classes.muted}`}>{body}</p>

                {optionStats && (
                  <>
                    <span
                      aria-hidden="true"
                      className={`my-3.5 block h-px w-10 ${classes.rule}`}
                    />
                    <dl aria-label="Ability scores" className="grid grid-cols-2 gap-x-5 lg:gap-x-6">
                      {entries.map(({ stat, value }, statIndex) => {
                        const isHighest = highestIsUnique && value === highest;
                        const isLastRow = statIndex >= entries.length - 2;

                        return (
                          <div
                            key={stat}
                            data-stat={stat}
                            data-highest={isHighest ? 'true' : undefined}
                            title={statDescription(stat)}
                            className={`relative flex flex-col py-1.5 ${
                              isHighest
                                ? 'before:pointer-events-none before:absolute before:inset-y-1 before:-left-2 before:w-[2px] before:rounded-full before:content-[""] ' +
                                  classes.highestEdge
                                : ''
                            } ${isLastRow ? '' : `border-b ${classes.divider}`}`}
                          >
                            <dt
                              className={`text-[10px] font-medium uppercase leading-tight tracking-[0.12em] md:text-[9px] md:tracking-[0.1em] lg:text-[10px] lg:tracking-[0.12em] ${
                                isHighest ? classes.text : classes.muted
                              }`}
                            >
                              {statLabel(stat)}
                            </dt>
                            <dd className="mt-1 flex items-baseline gap-2">
                              <span
                                data-stat-score={stat}
                                className={`text-2xl font-semibold leading-none tabular-nums ${classes.display} ${
                                  isHighest ? classes.highestScore : classes.text
                                }`}
                              >
                                {value}
                              </span>
                              <span
                                aria-hidden="true"
                                className={`h-3 w-px shrink-0 ${
                                  isHighest ? classes.highestRule : classes.tick
                                }`}
                              />
                              <span
                                data-stat-modifier={stat}
                                title="Bonus on a twenty-sided die check"
                                className={`font-mono text-[11px] leading-none tabular-nums ${classes.modifier}`}
                              >
                                {formatModifier(statModifier(value))}
                              </span>
                            </dd>
                          </div>
                        );
                      })}
                    </dl>
                  </>
                )}

                <div className="mt-auto pt-4">
                  <Button
                    onClick={() => chooseHero(index)}
                    disabled={isRateLimited || isSubmitting}
                    aria-busy={pendingIndex === index || undefined}
                    className={`group/cta h-auto w-full justify-between rounded-sm border bg-transparent px-4 py-3 text-[11px] font-medium uppercase tracking-[0.12em] transition-[background-color,border-color,color,transform] duration-200 ease-out active:duration-75 motion-reduce:transition-none disabled:opacity-40 ${classes.cta}`}
                  >
                    <span>{pendingIndex === index ? 'Choosing…' : 'Become This Hero'}</span>
                    <span
                      aria-hidden="true"
                      className="transition-transform duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/cta:translate-x-0.5 group-focus-visible/cta:translate-x-1"
                    >
                      <ArrowRight strokeWidth={1.75} className="h-3.5 w-3.5" />
                    </span>
                  </Button>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
};
