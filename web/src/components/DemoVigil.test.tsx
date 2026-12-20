import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { DemoVigil } from './DemoVigil';
import { gameTheme } from '../theme/gameTheme';
import type { SharedBudgetRead } from '../hooks/useSharedBudget';
import type { Budget, TokenBudget } from '../types/game';

const theme = gameTheme('fantasy');

const tokens = (overrides: Partial<TokenBudget> = {}): TokenBudget => ({
  enabled: true,
  limit: 200_000,
  used: 0,
  remaining: 200_000,
  ...overrides,
});

const budget = (overrides: Partial<Budget> = {}): Budget => ({
  enabled: true,
  source: 'server',
  limit: 20,
  used: 0,
  remaining: 20,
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

const ready = (value: Budget): SharedBudgetRead => ({
  status: 'ready',
  budget: value,
});

const renderVigil = (read: SharedBudgetRead) =>
  render(<DemoVigil read={read} theme={theme} />);

/** The wax heights of the rendered shelf, in px. */
const waxHeights = (root: HTMLElement) =>
  [
    ...root.querySelectorAll(
      '[data-testid="vigil-candles"] > span > span:last-child'
    ),
  ].map((element) => parseFloat((element as HTMLElement).style.height));

describe('DemoVigil', () => {
  it('holds its space while the budget is in flight', () => {
    renderVigil({ status: 'loading', budget: null });

    const wrapper = screen.getByTestId('demo-vigil');
    expect(wrapper.className).toContain('min-h-[4.5rem]');
    expect(screen.getByTestId('vigil-status')).toBeEmptyDOMElement();
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
  });

  it('renders nothing when the request failed', () => {
    const { container } = renderVigil({ status: 'failed', budget: null });
    expect(container).toBeEmptyDOMElement();
  });

  it('keeps a live region in place before the budget arrives', () => {
    const { rerender } = renderVigil({ status: 'loading', budget: null });
    const status = screen.getByTestId('vigil-status');
    expect(status).toHaveAttribute('aria-live', 'polite');
    expect(status).toHaveAttribute('aria-atomic', 'true');

    rerender(<DemoVigil read={ready(budget())} theme={theme} />);

    expect(screen.getByTestId('vigil-status')).toBe(status);
    expect(status).toHaveTextContent('20 of 20 demo calls are left today.');
  });

  it('waits for the provider instead of showing the local token counter', () => {
    renderVigil(
      ready(
        budget({
          limit: 0,
          remaining: null,
          tokens: tokens(),
        })
      )
    );

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      "The shared key's remaining requests appear after the first turn."
    );
    expect(screen.getByTestId('vigil-status')).not.toHaveTextContent('token');
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
  });

  it('falls back to calls when the token cap is the only local budget', () => {
    renderVigil(
      ready(
        budget({
          tokens: tokens({
            enabled: true,
            limit: 0,
            remaining: null,
          }),
        })
      )
    );

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      '20 of 20 demo calls are left today.'
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '8');
  });

  it('divides a provider-only quota by the provider limit', () => {
    renderVigil(
      ready(
        budget({
          source: 'provider',
          limit: 0,
          used: 0,
          remaining: 10,
          provider: {
            remainingRequests: 10,
            limitRequests: 50,
            resetRequests: '2m',
            remainingTokens: null,
            estimatedRuns: null,
          },
        })
      )
    );

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      'The shared key has 10 of 50 requests left.'
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '2');
    expect(screen.getByTestId('vigil-status')).toHaveTextContent(
      'Reported by the model provider; refills in about 2 min.'
    );
    expect(screen.getByTestId('vigil-status')).not.toHaveTextContent('midnight');
  });

  it('adds the full runs a provider quota still pays for', () => {
    renderVigil(
      ready(
        budget({
          source: 'provider',
          limit: 0,
          used: 0,
          remaining: 40,
          provider: {
            remainingRequests: 40,
            limitRequests: 100,
            resetRequests: '6h',
            remainingTokens: null,
            estimatedRuns: 1,
          },
        })
      )
    );

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      'The shared key has 40 of 100 requests left — about 1 more run.'
    );
  });

  it('warns when the provider quota no longer covers a run', () => {
    renderVigil(
      ready(
        budget({
          source: 'provider',
          limit: 0,
          used: 0,
          remaining: 12,
          provider: {
            remainingRequests: 12,
            limitRequests: 100,
            resetRequests: '6h',
            remainingTokens: null,
            estimatedRuns: 0,
          },
        })
      )
    );

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      'The shared key has 12 of 100 requests left — not enough left for a full run.'
    );
  });

  it('invites the first turn when the server has no figures yet', () => {
    const { container } = renderVigil(ready(budget({ remaining: null })));

    expect(within(container).getByTestId('vigil-statement')).toHaveTextContent(
      "The shared key's remaining requests appear after the first turn."
    );
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
  });

  it('names a missing shared budget without inventing a share', () => {
    renderVigil(ready(budget({ enabled: false, remaining: null })));

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      'No shared demo budget is kept on this server.'
    );
    expect(screen.queryByTestId('vigil-candles')).not.toBeInTheDocument();
  });

  it('still warns when the local token backstop is spent', () => {
    renderVigil(
      ready(
        budget({
          limit: 0,
          remaining: null,
          tokens: tokens({ used: 200_000, remaining: 0 }),
        })
      )
    );

    expect(screen.getByTestId('vigil-statement')).toHaveTextContent(
      "This instance's token backstop is spent, so model calls fail until midnight UTC."
    );
    expect(screen.getByTestId('vigil-candles')).toHaveAttribute('data-lit', '0');
  });

  it('burns spent candles down to stubs instead of dimming them', () => {
    const { container: full } = renderVigil(ready(budget()));
    expect(Math.max(...waxHeights(full))).toBe(18);

    const { container: spent } = renderVigil(
      ready(
        budget({
          source: 'provider',
          limit: 0,
          used: 0,
          remaining: 0,
          provider: {
            remainingRequests: 0,
            limitRequests: 100,
            resetRequests: '6h',
            remainingTokens: null,
            estimatedRuns: 0,
          },
        })
      )
    );

    expect(Math.max(...waxHeights(spent))).toBe(9);
    expect(within(spent).getByTestId('vigil-candles')).toHaveAttribute(
      'data-lit',
      '0'
    );
  });
});
