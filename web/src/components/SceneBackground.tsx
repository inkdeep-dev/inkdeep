import React, { useEffect, useRef, useState } from 'react';
import type { GameMode } from '../types/game';
import { assetUrl } from '../utils/assetUrl';

interface SceneBackgroundProps {
  /** Matched scene image URL; absent means the page gradient shows through. */
  imageUrl?: string | null;
  imageAlt?: string | null;
  mode: GameMode;
  /**
   * `backdrop` fills the viewport behind the whole screen. `inline` fills a
   * positioned parent (such as the mobile adventure header) so compact layouts
   * can show the art without full-width panels covering it.
   */
  variant?: 'backdrop' | 'inline';
  /** Extra classes on the layer, such as responsive visibility. */
  className?: string;
}

/**
 * A mode-aware scrim keeps page text legible over the painterly scene art.
 * Fantasy text is light, so it needs a dark scrim; fun mode text is dark and
 * needs a light one. Inline art carries text directly on top, so its scrim is
 * stronger than the full-viewport backdrop.
 */
const OVERLAY: Record<'backdrop' | 'inline', Record<GameMode, string>> = {
  backdrop: {
    fantasy:
      'bg-[linear-gradient(to_bottom,rgba(9,8,13,0.72),rgba(9,8,13,0.38),rgba(9,8,13,0.82))]',
    fun: 'bg-[linear-gradient(to_bottom,rgba(250,246,238,0.7),rgba(250,246,238,0.35),rgba(250,246,238,0.78))]',
  },
  inline: {
    fantasy:
      'bg-[linear-gradient(to_bottom,rgba(9,8,13,0.78),rgba(9,8,13,0.46),rgba(9,8,13,0.84))]',
    fun: 'bg-[linear-gradient(to_bottom,rgba(250,246,238,0.78),rgba(250,246,238,0.55),rgba(250,246,238,0.82))]',
  },
};

// How long the outgoing layer stays mounted while the incoming one fades in.
const CROSSFADE_MS = 1000;

/**
 * Full-viewport encounter art behind the adventure screen, or inline art in a
 * positioned parent. The image is preloaded before it is shown, so a slow or
 * broken asset simply leaves the existing gradient in place instead of
 * flashing an empty frame.
 */
export const SceneBackground: React.FC<SceneBackgroundProps> = ({
  imageUrl,
  imageAlt,
  mode,
  variant = 'backdrop',
  className = '',
}) => {
  const [current, setCurrent] = useState<string | null>(null);
  const [previous, setPrevious] = useState<string | null>(null);
  const [failed, setFailed] = useState<ReadonlySet<string>>(() => new Set());
  const currentRef = useRef<string | null>(null);
  // Static art and API payloads both carry root-relative paths; the base path
  // is only known at build time, so resolve here rather than in the data.
  const src = assetUrl(imageUrl);

  useEffect(() => {
    currentRef.current = current;
  }, [current]);

  useEffect(() => {
    if (!src) {
      setPrevious(currentRef.current);
      setCurrent(null);
      return;
    }
    if (src === currentRef.current || failed.has(src)) {
      return;
    }

    let cancelled = false;
    const image = new Image();
    image.decoding = 'async';
    image.onload = () => {
      if (cancelled) return;
      setPrevious(currentRef.current);
      setCurrent(src);
    };
    image.onerror = () => {
      if (cancelled) return;
      setFailed((known) => new Set(known).add(src));
      setPrevious(currentRef.current);
      setCurrent(null);
    };
    image.src = src;

    return () => {
      cancelled = true;
      image.onload = null;
      image.onerror = null;
    };
  }, [src, failed]);

  useEffect(() => {
    if (!previous) return;
    const timer = window.setTimeout(() => setPrevious(null), CROSSFADE_MS);
    return () => window.clearTimeout(timer);
  }, [previous]);

  if (!current && !previous) {
    return null;
  }

  // Negative z-indexes behind an isolating parent are fragile on iOS Safari;
  // screens paint their content at z-10 and these layers sit at z-0 instead.
  const layerClassName =
    variant === 'inline'
      ? `pointer-events-none absolute inset-0 overflow-hidden ${className}`.trim()
      : `pointer-events-none fixed inset-0 z-0 overflow-hidden ${className}`.trim();

  return (
    <div className={layerClassName} data-variant={variant}>
      {previous && (
        <img
          key={`previous-${previous}`}
          src={previous}
          alt=""
          aria-hidden="true"
          className="absolute inset-0 h-full w-full object-cover"
        />
      )}
      {current && (
        <img
          key={`current-${current}`}
          src={current}
          alt={imageAlt ?? ''}
          className="absolute inset-0 h-full w-full animate-scene-in object-cover motion-reduce:animate-none"
        />
      )}
      <div
        className={`absolute inset-0 ${OVERLAY[variant][mode]}`}
        aria-hidden="true"
      />
    </div>
  );
};
