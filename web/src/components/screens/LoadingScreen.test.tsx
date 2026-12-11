import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { LoadingScreen } from './LoadingScreen';

vi.mock('../../contexts/GameContext', () => ({
  useGame: () => ({ gameMode: 'fantasy' }),
}));

describe('LoadingScreen', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('mentions the sleeping demo only after the wait has grown long', () => {
    render(<LoadingScreen />);

    expect(screen.queryByText(/Waking the dungeon/)).not.toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(6_000);
    });

    expect(screen.getByText(/Waking the dungeon/)).toBeInTheDocument();
  });

  it('does not announce the cold start for a warm request', () => {
    render(<LoadingScreen />);

    act(() => {
      vi.advanceTimersByTime(2_000);
    });

    expect(screen.queryByText(/Waking the dungeon/)).not.toBeInTheDocument();
  });
});
