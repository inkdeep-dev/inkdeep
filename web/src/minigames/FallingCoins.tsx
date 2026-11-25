import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Coins } from 'lucide-react';

import type { MinigameProps } from './types';

/** Horizontal positions, in percent, where coins may appear. */
const LANES = [20, 50, 80];
/** How long a coin stays catchable before it falls out of view. */
export const COIN_FALL_MS = 1_600;
/** Cadence of new coins. */
export const COIN_SPAWN_MS = 550;
/** A busier arena is impossible to follow, especially on a phone. */
const MAX_ACTIVE_COINS = 6;

interface FallingCoin {
  id: number;
  lane: number;
}

/**
 * Collect falling coins during a wait.
 *
 * Pointer and touch collect a coin by tapping it. Keyboard players move the
 * basket with the arrow keys and press Space or Enter to scoop up the oldest
 * coin, so the game never depends on precise pointing. Motion is optional: with
 * `prefers-reduced-motion` the coins appear in place and can still be collected.
 */
export const FallingCoins: React.FC<MinigameProps> = ({ onCoin }) => {
  const [coins, setCoins] = useState<FallingCoin[]>([]);
  const [lane, setLane] = useState(1);
  const coinsRef = useRef<FallingCoin[]>([]);
  const nextId = useRef(0);
  const timers = useRef(new Map<number, number>());
  const onCoinRef = useRef(onCoin);
  onCoinRef.current = onCoin;

  const dropCoin = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer !== undefined) window.clearTimeout(timer);
    timers.current.delete(id);
    coinsRef.current = coinsRef.current.filter((coin) => coin.id !== id);
    setCoins(coinsRef.current);
  }, []);

  const collect = useCallback(
    (id: number) => {
      if (!coinsRef.current.some((coin) => coin.id === id)) return;
      dropCoin(id);
      onCoinRef.current(1);
    },
    [dropCoin]
  );

  const collectOldest = useCallback(() => {
    const target = coinsRef.current[0];
    if (target) collect(target.id);
  }, [collect]);

  useEffect(() => {
    const spawn = () => {
      if (coinsRef.current.length >= MAX_ACTIVE_COINS) return;
      const id = nextId.current++;
      const laneIndex = Math.floor(Math.random() * LANES.length);
      coinsRef.current = [...coinsRef.current, { id, lane: laneIndex }];
      setCoins(coinsRef.current);
      timers.current.set(
        id,
        window.setTimeout(() => dropCoin(id), COIN_FALL_MS)
      );
    };

    spawn();
    const interval = window.setInterval(spawn, COIN_SPAWN_MS);
    const activeTimers = timers.current;
    return () => {
      window.clearInterval(interval);
      activeTimers.forEach((timer) => window.clearTimeout(timer));
      activeTimers.clear();
    };
  }, [dropCoin]);

  const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'ArrowLeft') {
      event.preventDefault();
      setLane((current) => Math.max(0, current - 1));
      return;
    }
    if (event.key === 'ArrowRight') {
      event.preventDefault();
      setLane((current) => Math.min(LANES.length - 1, current + 1));
      return;
    }
    if (event.key === ' ' || event.key === 'Enter' || event.key === 'Spacebar') {
      event.preventDefault();
      collectOldest();
    }
  };

  return (
    <div
      role="group"
      aria-label="Falling coins"
      data-testid="falling-coins"
      tabIndex={0}
      onKeyDown={handleKeyDown}
      className="relative h-32 w-full cursor-pointer overflow-hidden rounded-lg border border-white/20 bg-black/25 outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
    >
      {coins.map((coin) => (
        <button
          key={coin.id}
          type="button"
          aria-label="Coin"
          data-testid="falling-coin"
          onClick={() => collect(coin.id)}
          style={{ left: `${LANES[coin.lane]}%` }}
          className="coin-fall absolute top-0 -translate-x-1/2 rounded-full p-1 text-lg leading-none transition-transform hover:scale-125 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <Coins aria-hidden="true" strokeWidth={1.75} className="h-5 w-5 text-amber-300" />
        </button>
      ))}
      <div
        aria-hidden="true"
        data-testid="coin-basket"
        className="absolute inset-x-0 bottom-0 flex h-1/4 items-end justify-around rounded-b-lg bg-white/10"
      >
        {LANES.map((position, index) => (
          <div
            key={position}
            data-lane={index}
            data-active={index === lane}
            className={`h-2 w-12 rounded-full transition-colors ${
              index === lane ? 'bg-amber-300' : 'bg-amber-200/40'
            }`}
          />
        ))}
      </div>
    </div>
  );
};
