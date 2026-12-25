import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import { ByokPanel } from './ByokPanel';
import { gameTheme } from '../theme/gameTheme';
import type { Budget, ByokSettings, GameContextType } from '../types/game';

const context = vi.hoisted(() => ({ game: null as unknown }));

vi.mock('../contexts/GameContext', () => ({
  useGame: () => context.game,
}));

const theme = gameTheme('fantasy');

const makeContext = (overrides: Partial<GameContextType> = {}): GameContextType => ({
  gameState: null,
  gameMode: 'fantasy',
  currentScreen: 'landing',
  rateLimitedUntil: null,
  quotaNotice: null,
  byok: null,
  byokRemembered: false,
  setGameMode: vi.fn(),
  setCurrentScreen: vi.fn(),
  setByok: vi.fn(),
  setByokRemembered: vi.fn(),
  forgetByok: vi.fn(),
  startGame: vi.fn().mockResolvedValue(undefined),
  setGameState: vi.fn(),
  selectCharacter: vi.fn(),
  makeChoice: vi.fn().mockResolvedValue(true),
  nextFloor: vi.fn().mockResolvedValue(true),
  rerollCheck: vi.fn().mockResolvedValue(true),
  purchaseItem: vi.fn().mockResolvedValue(true),
  useItem: vi.fn().mockResolvedValue(true),
  recentRuns: [],
  continueRun: vi.fn().mockResolvedValue(true),
  forgetRun: vi.fn(),
  startOver: vi.fn(),
  ...overrides,
});

const stored = (): ByokSettings => ({
  provider: 'groq',
  supplied: 'synthetic-value',
  model: '',
});

const budget = (overrides: Partial<Budget> = {}): Budget => ({
  enabled: true,
  configured: true,
  capped: true,
  byok: { required: false, accepted: true },
  source: 'server',
  limit: 10,
  used: 2,
  remaining: 8,
  resetsAt: 1_700_000_000,
  provider: null,
  tokens: {
    enabled: false,
    limit: 0,
    used: 0,
    remaining: null,
  },
  ...overrides,
});

describe('ByokPanel', () => {
  it('offers the free shared key first and keeps the personal form closed', () => {
    const game = makeContext();
    context.game = game;
    render(<ByokPanel theme={theme} />);

    expect(screen.getByRole('button', { name: /free demo key/i })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    expect(screen.getByRole('button', { name: /your own key/i })).toHaveAttribute(
      'aria-pressed',
      'false'
    );
    expect(screen.queryByLabelText('OpenAI key')).not.toBeInTheDocument();
    // The disclosure describes a personal key, so the demo tab must not show it.
    expect(screen.queryByTestId('byok-disclosure')).not.toBeInTheDocument();
  });

  it('shows the shared key remaining resources', () => {
    const game = makeContext();
    context.game = game;
    render(<ByokPanel theme={theme} budget={budget()} />);

    expect(screen.getByTestId('free-provider-status')).toHaveTextContent(
      '8 demo calls left'
    );
  });

  it('waits for the provider instead of showing the local token counter', () => {
    const game = makeContext();
    context.game = game;
    render(
      <ByokPanel
        theme={theme}
        budget={budget({
          limit: 0,
          remaining: null,
          tokens: {
            enabled: true,
            limit: 50000,
            used: 20000,
            remaining: 30000,
          },
        })}
      />
    );

    expect(screen.getByTestId('free-provider-status')).toHaveTextContent(
      'Shared daily budget, reported after the first turn'
    );
  });

  it('reports a spent token backstop on the free option', () => {
    const game = makeContext();
    context.game = game;
    render(
      <ByokPanel
        theme={theme}
        budget={budget({
          limit: 0,
          remaining: null,
          tokens: {
            enabled: true,
            limit: 50000,
            used: 50000,
            remaining: 0,
          },
        })}
      />
    );

    expect(screen.getByTestId('free-provider-status')).toHaveTextContent(
      'No demo capacity left until midnight'
    );
  });

  it('reports an uncapped shared key as active', () => {
    const game = makeContext();
    context.game = game;
    render(
      <ByokPanel
        theme={theme}
        budget={budget({
          enabled: false,
          configured: true,
          capped: false,
          remaining: null,
        })}
      />
    );

    expect(screen.getByTestId('free-provider-status')).toHaveTextContent(
      'Shared demo key active'
    );
  });

  it('opens the personal form when the shared budget is exhausted', () => {
    const game = makeContext();
    context.game = game;
    render(<ByokPanel theme={theme} defaultOpen />);

    expect(screen.getByLabelText('OpenAI key')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /your own key/i })).toHaveAttribute(
      'aria-pressed',
      'true'
    );
    expect(screen.getByTestId('byok-disclosure')).toHaveTextContent(
      'Your key is sent to the Inkdeep API and forwarded to the provider. It is not stored.'
    );
  });

  it('switches back to the free key and clears the personal key', () => {
    const forgetByok = vi.fn();
    const game = makeContext({ byok: stored(), forgetByok });
    context.game = game;
    render(<ByokPanel theme={theme} />);

    fireEvent.click(screen.getByRole('button', { name: /free demo key/i }));

    expect(forgetByok).toHaveBeenCalledTimes(1);
    expect(screen.queryByLabelText('Groq key')).not.toBeInTheDocument();
  });

  it('submits a trimmed key without remembering it by default', () => {
    const setByok = vi.fn();
    const game = makeContext({ setByok });
    context.game = game;
    render(<ByokPanel theme={theme} defaultOpen />);

    fireEvent.change(screen.getByLabelText('OpenAI key'), {
      target: { value: '  synthetic-value  ' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Use key' }));

    expect(setByok).toHaveBeenCalledWith({
      provider: 'openai',
      supplied: 'synthetic-value',
      model: '',
    });
  });

  it('marks the key field as a non-autocompleted password', () => {
    const game = makeContext();
    context.game = game;
    render(<ByokPanel theme={theme} defaultOpen />);

    const field = screen.getByLabelText('OpenAI key');
    expect(field).toHaveAttribute('type', 'password');
    expect(field).toHaveAttribute('autocomplete', 'off');
    expect(field).toHaveAttribute('spellcheck', 'false');
  });

  it('forgets the key from the Forget action', () => {
    const forgetByok = vi.fn();
    const game = makeContext({ byok: stored(), forgetByok });
    context.game = game;
    render(<ByokPanel theme={theme} />);

    fireEvent.click(screen.getByRole('button', { name: 'Forget key' }));

    expect(forgetByok).toHaveBeenCalledTimes(1);
    expect(screen.queryByDisplayValue('synthetic-value')).not.toBeInTheDocument();
  });

  it('leaves the fuel statement to the landing page in personal-key mode', () => {
    const game = makeContext();
    context.game = game;
    render(<ByokPanel theme={theme} budget={budget()} defaultOpen />);

    expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument();
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
    expect(screen.getByLabelText('OpenAI key')).toBeInTheDocument();
  });

  it('remembers only when the player opts in', () => {
    const setByokRemembered = vi.fn();
    const game = makeContext({ setByokRemembered });
    context.game = game;
    render(<ByokPanel theme={theme} defaultOpen />);

    fireEvent.click(screen.getByRole('checkbox', { name: /remember in this tab/i }));

    expect(setByokRemembered).toHaveBeenCalledWith(true);
  });
});
