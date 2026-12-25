import React, { useState } from 'react';
import { ArrowRight } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useGame } from '../../contexts/GameContext';
import { StaticScreenBackground } from '../StaticScreenBackground';
import { RepoLink } from '../RepoLink';
import { ByokPanel, type ProviderMode } from '../ByokPanel';
import { DemoVigil } from '../DemoVigil';
import { ReleaseScroll, type ReleaseEntry } from '../ReleaseScroll';
import { useSharedBudget } from '../../hooks/useSharedBudget';
import { resolveRepoUrl } from '../../utils/repoUrl';
import { gameTheme } from '../../theme/gameTheme';
import releaseData from '../../generated/releases.json';

/**
 * The title screen is the brand's front door, so it keeps the dark editorial
 * identity in both modes; only the committed art changes behind it.
 */
export const LandingScreen: React.FC = () => {
  const {
    gameMode,
    rateLimitedUntil,
    quotaNotice,
    byok,
    recentRuns,
    setCurrentScreen,
    continueRun,
    forgetRun,
  } = useGame();
  const budgetRead = useSharedBudget(rateLimitedUntil);
  const { budget } = budgetRead;
  const [providerMode, setProviderMode] = useState<ProviderMode>('free');
  const classes = gameTheme('fantasy');

  // The provider's quota is the real ceiling, so an exhausted provider counts
  // even while this instance's own token counter still has room.
  const providerRemaining = budget?.provider?.remainingRequests ?? null;
  const exhausted = Boolean(
    (providerRemaining !== null && providerRemaining <= 0) ||
      (budget?.tokens.enabled && budget.tokens.remaining === 0) ||
      (!budget?.tokens.enabled && budget?.enabled && budget.remaining === 0)
  );
  // While the budget read is in flight, keep showing the status so the layout
  // does not jump; once it arrives, only a capped installation shows a meter.
  const budgetCapped = budget ? budget.capped : true;
  const showProviderPanel =
    !budget || budget.byok.required || budget.byok.accepted;

  // The shared pool is the demo key's business. A player on their own key does
  // not draw on it, and a spent pool stays visible because that is why the
  // personal-key form opened.
  const showDemoStatus =
    budgetCapped && !byok && (providerMode === 'free' || exhausted);

  // The release workflow bakes its tag in. A local or manual build has no tag,
  // so the colophon disappears rather than rendering an empty or broken line.
  const appVersion = (import.meta.env.VITE_APP_VERSION ?? '').trim();
  const repoUrl = resolveRepoUrl(import.meta.env.VITE_REPO_URL).replace(/\/+$/, '');
  const releaseUrl = appVersion && repoUrl
    ? `${repoUrl}/releases/tag/${encodeURIComponent(appVersion)}`
    : null;
  const chronicle = releaseData as ReleaseEntry[];

  return (
    <div
      className={`relative isolate flex min-h-screen items-center justify-center ${classes.bg} ${classes.sans}`}
    >
      <StaticScreenBackground screen="landing" mode={gameMode} />
      <div aria-hidden="true" className={`pointer-events-none fixed inset-0 z-0 ${classes.scrim}`} />
      <div
        className={`relative z-10 mx-auto w-full min-w-0 max-w-2xl space-y-10 px-6 py-16 text-center motion-reduce:animate-none animate-fade-in ${classes.text}`}
      >
        <div className="space-y-5">
          <p className={`text-[11px] font-medium uppercase tracking-[0.34em] ${classes.accent}`}>
            A Solo Text Adventure
          </p>
          <h1
            className={`break-words text-[11vw] font-medium leading-none tracking-[0.14em] sm:text-6xl md:text-8xl ${classes.display}`}
          >
            INKDEEP
          </h1>
          <span aria-hidden="true" className={`mx-auto block h-px w-16 ${classes.rule}`} />
          <p className={`text-lg leading-snug md:text-xl ${classes.muted}`}>
            No two runs end the same way.
          </p>
          <p className={`mx-auto max-w-xl text-sm leading-relaxed md:text-base ${classes.muted}`}>
            A hero, a dungeon, and a dungeon master inventing it as you go.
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

        {recentRuns.length > 0 && (
          <section
            aria-label="Recent runs"
            className={`mx-auto max-w-md rounded-sm p-3 text-left ${classes.panel}`}
          >
            <p className={`text-[10px] font-medium uppercase tracking-[0.22em] ${classes.accent}`}>
              Recent runs
            </p>
            <ul className="mt-2">
              {recentRuns.map((run) => (
                <li
                  key={run.uuid}
                  className={`flex items-center justify-between gap-3 border-b py-2 last:border-b-0 last:pb-0 ${classes.divider}`}
                >
                  <div className="min-w-0">
                    <p className={`break-words text-sm leading-snug ${classes.text}`}>
                      {run.heroName}
                    </p>
                    <p className={`text-[11px] ${classes.muted}`}>
                      {run.mode === 'fun' ? 'Fun' : 'Fantasy'} · Floor {run.currentFloor} of{' '}
                      {run.maxFloors}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void continueRun(run.uuid)}
                      aria-label={`Continue ${run.heroName}'s run`}
                      className={`h-auto rounded-sm border bg-transparent px-2.5 py-1 text-[10px] font-medium uppercase tracking-[0.14em] ${classes.cta}`}
                    >
                      Continue
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => forgetRun(run.uuid)}
                      aria-label={`Forget ${run.heroName}'s run`}
                      className={`h-auto rounded-sm px-2 py-1 text-[10px] font-medium uppercase tracking-[0.14em] ${classes.link}`}
                    >
                      Forget
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        )}

        {showDemoStatus && (
          <DemoVigil read={budgetRead} theme={classes} className="mx-auto max-w-md" />
        )}

        {showProviderPanel && exhausted && (
          <p
            data-testid="byok-exhausted-note"
            className={`text-[11px] leading-relaxed ${classes.muted}`}
          >
            Use your own key to keep playing.
          </p>
        )}

        {showProviderPanel && (
          <ByokPanel
            theme={classes}
            budget={budget}
            defaultOpen={exhausted || Boolean(quotaNotice?.recoverable)}
            onModeChange={setProviderMode}
            className="mx-auto max-w-xl"
          />
        )}

        <footer className="space-y-2">
          <RepoLink
            theme={classes}
            lead="Built in the open — source, docs, and contribution guide on"
            className="text-[11px]"
          />
          {appVersion && (
            // The tag keeps its exact case (`v0.4.1`); uppercasing the line
            // would display `V0.4.1` and stop matching the release.
            <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1">
              <p className={`text-[11px] tracking-[0.18em] ${classes.muted}`}>
                {releaseUrl ? (
                  <a
                    href={releaseUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`Release ${appVersion}`}
                    className={`rounded-sm ${classes.link}`}
                  >
                    {appVersion}
                  </a>
                ) : (
                  appVersion
                )}
              </p>
              <ReleaseScroll releases={chronicle} theme={classes} />
            </div>
          )}
        </footer>
      </div>
    </div>
  );
};
