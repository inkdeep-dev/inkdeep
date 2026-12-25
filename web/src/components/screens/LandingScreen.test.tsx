import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { LandingScreen } from './LandingScreen';
import type { Budget, GameContextType, TokenBudget } from '../../types/game';

const context = vi.hoisted(() => ({ game: null as unknown }));
const getBudget = vi.hoisted(() => vi.fn());

vi.mock('../../contexts/GameContext', () => ({
  useGame: () => context.game,
}));

vi.mock('../../utils/api', () => ({
  gameApi: { getBudget },
}));

const budget = (overrides: Partial<Budget> = {}): Budget => ({
  enabled: true,
  configured: true,
  capped: true,
  byok: { required: false, accepted: true },
  source: 'server',
  limit: 5,
  used: 2,
  remaining: 3,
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

const tokenBudget = (overrides: Partial<TokenBudget> = {}): TokenBudget => ({
  enabled: true,
  limit: 200_000,
  used: 2_000,
  remaining: 198_000,
  ...overrides,
});

const makeContext = (overrides: Partial<GameContextType> = {}): GameContextType => ({
  gameState: null,
  gameMode: 'fantasy',
  currentScreen: 'landing',
  rateLimitedUntil: null,
  quotaNotice: null,
  byok: null,
  byokRemembered: false,
  setByok: vi.fn(),
  setByokRemembered: vi.fn(),
  forgetByok: vi.fn(),
  setGameMode: vi.fn(),
  setCurrentScreen: vi.fn(),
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

const renderScreen = (overrides: Partial<GameContextType> = {}) => {
  context.game = makeContext(overrides);
  return render(<LandingScreen />);
};

describe('LandingScreen demo vigil', () => {
  beforeEach(() => {
    context.game = null;
    getBudget.mockReset();
  });

  it('waits for the provider quota instead of showing a token pool', async () => {
    getBudget.mockResolvedValue(
      budget({ limit: 0, remaining: null, tokens: tokenBudget() })
    );

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "The shared key's remaining requests appear after the first turn."
    );
    expect(screen.getByTestId('vigil-status')).not.toHaveTextContent('token pool');
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
    expect(getBudget).toHaveBeenCalledTimes(1);
  });

  it('puts every candle out when the token backstop is spent and opens the key picker', async () => {
    getBudget.mockResolvedValue(
      budget({
        limit: 0,
        remaining: null,
        tokens: tokenBudget({ used: 200_000, remaining: 0 }),
      })
    );

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      "This instance's token backstop is spent, so model calls fail until midnight UTC."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '0');
    expect(await screen.findByTestId('byok-exhausted-note')).toHaveTextContent(
      'Use your own key to keep playing.'
    );
    expect(screen.getByLabelText('OpenAI key')).toBeInTheDocument();
  });

  it('states the call budget when the server does not meter tokens', async () => {
    getBudget.mockResolvedValue(budget());

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      '3 of 5 demo calls are left today.'
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '5');
  });

  it('describes the lower provider quota and drops the midnight line', async () => {
    getBudget.mockResolvedValue(
      budget({
        source: 'both',
        used: 1,
        remaining: 2,
        provider: {
          remainingRequests: 2,
          limitRequests: 30,
          resetRequests: '2m59s',
          remainingTokens: 150000,
          estimatedRuns: 0,
        },
      })
    );

    renderScreen();

    const status = await screen.findByTestId('vigil-status');
    expect(status).toHaveTextContent(
      'The shared key has 2 of 30 requests left — not enough left for a full run.'
    );
    expect(status).toHaveTextContent(
      'Reported by the model provider; refills in about 3 min.'
    );
    expect(status).not.toHaveTextContent('midnight');
  });

  it('shows only the provider card when the server has no key', async () => {
    getBudget.mockResolvedValue(
      budget({
        enabled: false,
        configured: false,
        capped: false,
        byok: { required: true, accepted: true },
        remaining: null,
      })
    );

    renderScreen();

    await waitFor(() =>
      expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument()
    );
    expect(screen.getByTestId('byok-panel')).toBeVisible();
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
  });

  it('hides the budget meter on an uncapped shared key without claiming it is missing', async () => {
    getBudget.mockResolvedValue(
      budget({
        enabled: false,
        configured: true,
        capped: false,
        byok: { required: false, accepted: true },
        remaining: null,
      })
    );

    renderScreen();

    await waitFor(() =>
      expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument()
    );
    expect(screen.getByTestId('free-provider-status')).toHaveTextContent(
      'Shared demo key active'
    );
    expect(screen.queryByText(/No shared demo budget/)).not.toBeInTheDocument();
  });

  it('shows neither the meter nor the key card on a local model', async () => {
    getBudget.mockResolvedValue(
      budget({
        enabled: false,
        configured: true,
        capped: false,
        byok: { required: false, accepted: false },
        remaining: null,
      })
    );

    renderScreen();

    await waitFor(() =>
      expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument()
    );
    expect(screen.queryByTestId('byok-panel')).not.toBeInTheDocument();
    expect(screen.queryByTestId('byok-exhausted-note')).not.toBeInTheDocument();
  });

  it('keeps the key card when a capped demo has no personal-key option', async () => {
    getBudget.mockResolvedValue(
      budget({
        enabled: true,
        configured: true,
        capped: true,
        byok: { required: false, accepted: false },
      })
    );

    renderScreen();

    expect(await screen.findByTestId('vigil-statement')).toBeInTheDocument();
    expect(screen.queryByTestId('byok-panel')).not.toBeInTheDocument();
  });

  it('shows the key card alone when a personal key is required but not capped', async () => {
    getBudget.mockResolvedValue(
      budget({
        enabled: false,
        configured: true,
        capped: false,
        byok: { required: true, accepted: true },
        remaining: null,
      })
    );

    renderScreen();

    await waitFor(() =>
      expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument()
    );
    expect(screen.getByTestId('byok-panel')).toBeVisible();
  });

  it('renders nothing after a failed request and still lets the player enter', async () => {
    getBudget.mockRejectedValue(new Error('offline'));

    const setCurrentScreen = vi.fn();
    renderScreen({ setCurrentScreen });

    await screen.findByText('Enter the dungeon');
    await waitFor(() =>
      expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument()
    );

    screen.getByRole('button', { name: 'Enter the dungeon' }).click();
    expect(setCurrentScreen).toHaveBeenCalledWith('setup');
  });

  it('scopes the demo status to the shared key', async () => {
    getBudget.mockResolvedValue(budget({ tokens: tokenBudget() }));

    renderScreen();
    expect(await screen.findByTestId('vigil-statement')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Your own key/ }));
    expect(screen.queryByTestId('demo-vigil')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Free demo key/ }));
    expect(screen.getByTestId('demo-vigil')).toBeInTheDocument();
  });

  it('keeps one polite live region and refreshes it after a rate limit', async () => {
    getBudget.mockResolvedValue(budget());

    const { rerender } = renderScreen();
    await screen.findByTestId('vigil-status');

    const status = screen.getByTestId('vigil-status');
    expect(status).toHaveAttribute('aria-live', 'polite');
    expect(status).toHaveAttribute('aria-atomic', 'true');
    expect(screen.getAllByRole('status')).toHaveLength(1);

    getBudget.mockResolvedValue(budget({ used: 4, remaining: 1 }));
    context.game = makeContext({ rateLimitedUntil: Date.now() + 1_000 });
    rerender(<LandingScreen />);

    expect(await screen.findByTestId('vigil-statement')).toHaveTextContent(
      '1 of 5 demo calls are left today.'
    );
    expect(screen.getByTestId('vigil-status')).toBe(status);
    expect(getBudget).toHaveBeenCalledTimes(2);
  });
});

describe('LandingScreen recent runs', () => {
  beforeEach(() => {
    context.game = null;
    getBudget.mockReset();
    getBudget.mockResolvedValue(budget());
  });

  const runs = [
    {
      uuid: '11111111-1111-4111-8111-111111111111',
      heroName: 'Mira',
      mode: 'fantasy' as const,
      currentFloor: 3,
      maxFloors: 15,
      updatedAt: 20,
    },
    {
      uuid: '22222222-2222-4222-8222-222222222222',
      heroName: 'Bo',
      mode: 'fun' as const,
      currentFloor: 1,
      maxFloors: 15,
      updatedAt: 10,
    },
  ];

  it('lists recent runs with Continue and Forget controls', async () => {
    const continueRun = vi.fn().mockResolvedValue(true);
    const forgetRun = vi.fn();
    renderScreen({ recentRuns: runs, continueRun, forgetRun });

    const section = await screen.findByRole('region', { name: 'Recent runs' });
    expect(section).toHaveTextContent('Mira');
    expect(section).toHaveTextContent('Fantasy · Floor 3 of 15');
    expect(section).toHaveTextContent('Bo');
    expect(section).toHaveTextContent('Fun · Floor 1 of 15');

    fireEvent.click(screen.getByRole('button', { name: "Continue Mira's run" }));
    expect(continueRun).toHaveBeenCalledWith(runs[0].uuid);
    fireEvent.click(screen.getByRole('button', { name: "Forget Bo's run" }));
    expect(forgetRun).toHaveBeenCalledWith(runs[1].uuid);
  });

  it('hides the list when there are no recent runs', async () => {
    renderScreen({ recentRuns: [] });
    await screen.findByTestId('vigil-status');
    expect(screen.queryByRole('region', { name: 'Recent runs' })).not.toBeInTheDocument();
  });
});

describe('LandingScreen release colophon', () => {
  beforeEach(() => {
    getBudget.mockReset();
    getBudget.mockResolvedValue(budget());
  });

  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it('links the built release tag to its release notes', async () => {
    vi.stubEnv('VITE_APP_VERSION', 'v0.4.1');
    vi.stubEnv('VITE_REPO_URL', 'https://github.com/inkdeep-dev/inkdeep');

    renderScreen();
    await screen.findByTestId('vigil-status');

    const link = screen.getByRole('link', { name: 'Release v0.4.1' });
    expect(link).toHaveTextContent('v0.4.1');
    expect(link).toHaveAttribute(
      'href',
      'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.1'
    );
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });

  it.each(['', '   '])('renders no version when the build tag is blank (%j)', async (value) => {
    vi.stubEnv('VITE_APP_VERSION', value);

    renderScreen();
    await screen.findByTestId('vigil-status');

    expect(screen.queryByRole('link', { name: /^Release / })).not.toBeInTheDocument();
    expect(screen.queryByText(/^v\d/)).not.toBeInTheDocument();
  });

  it('keeps the tag as text when outbound links are disabled', async () => {
    vi.stubEnv('VITE_APP_VERSION', 'v0.4.1');
    vi.stubEnv('VITE_REPO_URL', '');

    renderScreen();
    await screen.findByTestId('vigil-status');

    expect(screen.getByText('v0.4.1')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Release v0.4.1' })).not.toBeInTheDocument();
  });
});
