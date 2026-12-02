import React, { useEffect, useState } from 'react';
import { KeyRound } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { LanternBudget } from './LanternBudget';
import { useGame } from '../contexts/GameContext';
import type { GameTheme } from '../theme/gameTheme';
import type { Budget, ByokSettings, ProviderId } from '../types/game';

const PROVIDERS: { id: ProviderId; label: string; defaultModel: string }[] = [
  { id: 'openai', label: 'OpenAI', defaultModel: 'gpt-4o-mini' },
  { id: 'groq', label: 'Groq', defaultModel: 'llama-3.3-70b-versatile' },
  { id: 'gemini', label: 'Google Gemini', defaultModel: 'gemini-2.5-flash-lite' },
];

type Mode = 'free' | 'own';

function providerLabel(provider: ProviderId): string {
  return PROVIDERS.find((entry) => entry.id === provider)?.label ?? provider;
}

function providerDefaults(provider: ProviderId) {
  return PROVIDERS.find((entry) => entry.id === provider) ?? PROVIDERS[0];
}

/** The shared demo key's remaining fuel, in the same units as the lantern. */
function freeBudgetStatus(budget?: Budget | null): {
  text: string;
  exhausted: boolean;
} {
  const tokens = budget?.tokens;
  if (tokens?.enabled && tokens.limit > 0 && tokens.remaining !== null) {
    if (tokens.remaining <= 0) {
      return { text: 'No demo fuel left today', exhausted: true };
    }
    return {
      text: `${tokens.remaining} of ${tokens.limit} tokens left`,
      exhausted: false,
    };
  }
  if (budget?.enabled && budget.remaining !== null) {
    if (budget.remaining <= 0) {
      return { text: 'No demo calls left today', exhausted: true };
    }
    return {
      text: `${budget.remaining} demo ${budget.remaining === 1 ? 'call' : 'calls'} left`,
      exhausted: false,
    };
  }
  if (budget && !budget.enabled) {
    return { text: 'No shared demo budget configured', exhausted: false };
  }
  return { text: 'Shared, limited daily budget', exhausted: false };
}

/**
 * The free provider's remaining resources, rendered with the shared lantern.
 *
 * Token budgets use the lantern's fuel copy. Call budgets use the same gauge
 * in call units. When the server has no shared budget, the lantern stays empty
 * and names that state instead of hiding the resource line.
 */
function demoBudgetGauge(
  budget: Budget | null,
  theme: GameTheme
): React.ReactNode {
  if (!budget) return null;

  const tokens = budget.tokens;
  if (tokens.enabled && tokens.limit > 0 && tokens.remaining !== null) {
    return <LanternBudget tokens={tokens} theme={theme} className="mt-3" />;
  }

  const showCalls = budget.enabled && budget.remaining !== null;
  if (!showCalls) {
    return (
      <LanternBudget
        calls={{ limit: 1, remaining: 0, unavailable: true }}
        theme={theme}
        className="mt-3"
      />
    );
  }

  const remaining = budget.remaining ?? 0;
  const limit =
    budget.limit > 0
      ? budget.limit
      : budget.provider?.limitRequests ?? Math.max(remaining, 1);
  const serverRemaining =
    budget.limit > 0 ? Math.max(0, budget.limit - budget.used) : null;
  const providerRemaining = budget.provider?.remainingRequests ?? null;
  const providerBinding =
    providerRemaining !== null &&
    (serverRemaining === null || providerRemaining < serverRemaining);
  const note =
    providerBinding && serverRemaining === null
      ? "The model provider's shared, org-wide quota."
      : providerBinding
        ? "The model provider's shared, org-wide quota is lower right now."
        : undefined;

  return (
    <LanternBudget
      calls={{ limit, remaining, note }}
      theme={theme}
      className="mt-3"
    />
  );
}

interface ByokPanelProps {
  theme: GameTheme;
  /** Shared demo budget, shown as the free provider's remaining resources. */
  budget?: Budget | null;
  /** Start on the personal-key form, for example when the demo is spent. */
  defaultOpen?: boolean;
  className?: string;
}

/**
 * Provider choice for the shared demo: the free shared key or a personal key.
 *
 * The personal credential is held in memory by default. Remembering it is an
 * explicit opt-in that writes to this tab's session storage only; the panel
 * never uses localStorage, never logs the value, and clears it on Forget.
 */
export const ByokPanel: React.FC<ByokPanelProps> = ({
  theme,
  budget = null,
  defaultOpen = false,
  className = '',
}) => {
  const { byok, byokRemembered, setByok, setByokRemembered, forgetByok } = useGame();
  const [mode, setMode] = useState<Mode>(() =>
    defaultOpen || byok ? 'own' : 'free'
  );
  const [userSelected, setUserSelected] = useState(false);
  const [provider, setProvider] = useState<ProviderId>(byok?.provider ?? 'openai');
  const [model, setModel] = useState(byok?.model ?? '');
  const [supplied, setSupplied] = useState(byok?.supplied ?? '');

  const free = freeBudgetStatus(budget);
  const defaults = providerDefaults(provider);
  const canSubmit = supplied.trim().length > 0;

  useEffect(() => {
    // The landing screen learns the budget is spent after it mounts; open the
    // personal-key form then, unless the player already chose a mode.
    if (defaultOpen && !userSelected) setMode('own');
  }, [defaultOpen, userSelected]);

  useEffect(() => {
    if (!byok) return;
    setProvider(byok.provider);
    setModel(byok.model);
    setSupplied(byok.supplied);
  }, [byok]);

  const selectFree = () => {
    setUserSelected(true);
    setMode('free');
    forgetByok();
    setSupplied('');
    setModel('');
  };

  const selectOwn = () => {
    setUserSelected(true);
    setMode('own');
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const value = supplied.trim();
    if (!value) return;
    const settings: ByokSettings = {
      provider,
      supplied: value,
      model: model.trim(),
    };
    setUserSelected(true);
    setByok(settings);
    setMode('own');
  };

  return (
    <section
      data-testid="byok-panel"
      className={`w-full rounded-sm border px-4 py-3 text-left ${theme.panel} ${className}`.trim()}
    >
      <p className={`text-[10px] font-medium uppercase tracking-[0.22em] ${theme.muted}`}>
        Model Provider
      </p>

      <div role="group" aria-label="Model provider" className="mt-2 grid grid-cols-2 gap-2">
        <button
          type="button"
          aria-pressed={mode === 'free'}
          onClick={selectFree}
          className={`flex flex-col items-start gap-1 rounded-sm border bg-transparent px-3 py-2 text-left transition-[background-color,border-color,color] duration-200 motion-reduce:transition-none ${
            mode === 'free' ? theme.selected : theme.secondary
          }`}
        >
          <span className="text-[10px] font-medium uppercase tracking-[0.16em]">
            Free demo key
          </span>
          <span
            data-testid="free-provider-status"
            className={`text-[11px] leading-snug tracking-normal ${
              free.exhausted ? theme.error : theme.muted
            }`}
          >
            {free.text}
          </span>
        </button>

        <button
          type="button"
          aria-pressed={mode === 'own'}
          onClick={selectOwn}
          className={`flex flex-col items-start gap-1 rounded-sm border bg-transparent px-3 py-2 text-left transition-[background-color,border-color,color] duration-200 motion-reduce:transition-none ${
            mode === 'own' ? theme.selected : theme.secondary
          }`}
        >
          <span className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.16em]">
            <KeyRound aria-hidden="true" strokeWidth={1.5} className="h-3.5 w-3.5 shrink-0" />
            Your own key
          </span>
          <span className={`text-[11px] leading-snug tracking-normal ${theme.muted}`}>
            {byok
              ? `${providerLabel(byok.provider)} · ${byok.model || providerDefaults(byok.provider).defaultModel}`
              : 'OpenAI, Groq, or Gemini'}
          </span>
        </button>
      </div>

      {mode === 'free' && demoBudgetGauge(budget, theme)}

      {mode === 'free' ? (
        <p className={`mt-3 text-[11px] leading-relaxed ${theme.muted}`}>
          The shared demo key is used for this adventure. It has a limited daily
          budget, and the server stops new calls when it runs out.
        </p>
      ) : (
        <form id="byok-form" onSubmit={handleSubmit} className="mt-3 space-y-3">
          <div className="space-y-1.5">
            <label
              htmlFor="byok-provider"
              className={`text-[10px] font-medium uppercase tracking-[0.2em] ${theme.muted}`}
            >
              Provider
            </label>
            <select
              id="byok-provider"
              value={provider}
              onChange={(event) => setProvider(event.target.value as ProviderId)}
              className={`h-10 w-full rounded-sm border-2 px-3 text-sm focus:outline-none focus:ring-2 ${theme.field}`}
            >
              {PROVIDERS.map((entry) => (
                <option key={entry.id} value={entry.id}>
                  {entry.label}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="byok-key"
              className={`text-[10px] font-medium uppercase tracking-[0.2em] ${theme.muted}`}
            >
              {defaults.label} key
            </label>
            <Input
              id="byok-key"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={supplied}
              onChange={(event) => setSupplied(event.target.value)}
              placeholder={`Paste your ${defaults.label} key`}
              className={`h-10 rounded-sm border-2 focus:ring-2 ${theme.field}`}
            />
          </div>

          <div className="space-y-1.5">
            <label
              htmlFor="byok-model"
              className={`text-[10px] font-medium uppercase tracking-[0.2em] ${theme.muted}`}
            >
              Model (optional)
            </label>
            <Input
              id="byok-model"
              type="text"
              autoComplete="off"
              spellCheck={false}
              value={model}
              onChange={(event) => setModel(event.target.value)}
              placeholder={`Default: ${defaults.defaultModel}`}
              className={`h-10 rounded-sm border-2 focus:ring-2 ${theme.field}`}
            />
          </div>

          <div className="space-y-1.5">
            <label className={`flex items-start gap-2 text-[11px] leading-relaxed ${theme.muted}`}>
              <input
                type="checkbox"
                checked={byokRemembered}
                onChange={(event) => setByokRemembered(event.target.checked)}
                className="mt-0.5 h-3.5 w-3.5 accent-current"
              />
              <span>
                Remember in this tab
                {byokRemembered
                  ? ' — saved in this tab\'s session storage until you close it.'
                  : ''}
              </span>
            </label>
          </div>

          <div className="flex gap-2">
            <Button
              type="submit"
              disabled={!canSubmit}
              className={`h-9 rounded-sm border bg-transparent px-4 text-[10px] font-medium uppercase tracking-[0.16em] ${theme.cta}`}
            >
              {byok ? 'Update key' : 'Use key'}
            </Button>
            {byok && (
              <Button
                type="button"
                variant="outline"
                onClick={selectFree}
                className={`h-9 rounded-sm border bg-transparent px-4 text-[10px] font-medium uppercase tracking-[0.16em] ${theme.secondary}`}
              >
                Forget key
              </Button>
            )}
          </div>
        </form>
      )}

      <p
        data-testid="byok-disclosure"
        className={`mt-3 text-[11px] leading-relaxed ${theme.muted}`}
      >
        Your key is sent to the Inkdeep API and forwarded to the provider. It is not stored.
      </p>
    </section>
  );
};
