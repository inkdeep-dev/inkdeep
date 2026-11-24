import type { GameMode } from '../types/game';

/**
 * Screens whose layout never changes and therefore use committed art instead
 * of the encounter matcher.
 */
export type StaticScreen =
  | 'landing'
  | 'setup'
  | 'loading'
  | 'character'
  | 'defeat'
  | 'epilogue';

export interface ScreenArt {
  url: string;
  alt: string;
}

const ART: Record<StaticScreen, Partial<Record<GameMode, ScreenArt>>> = {
  landing: {
    fantasy: {
      url: '/images/static/landing-dungeon-gate.webp',
      alt: 'An ancient dungeon gate carved into a cliff at dusk.',
    },
  },
  setup: {
    fantasy: {
      url: '/images/static/setup-fantasy-gatehouse.webp',
      alt: 'A quiet stone gatehouse antechamber with an empty oak table and rolled maps.',
    },
    fun: {
      url: '/images/static/setup-fun-office-lobby.webp',
      alt: 'A beige office reception area with an empty laminate counter.',
    },
  },
  loading: {
    fantasy: {
      url: '/images/static/character-fantasy-hall-of-heroes.webp',
      alt: 'A vaulted stone hall with empty plinths and faded banners.',
    },
    fun: {
      url: '/images/static/character-fun-open-office.webp',
      alt: 'A bright open-plan office with rows of empty desks.',
    },
  },
  character: {
    fantasy: {
      url: '/images/static/character-fantasy-hall-of-heroes.webp',
      alt: 'A vaulted stone hall with empty plinths and faded banners.',
    },
    fun: {
      url: '/images/static/character-fun-open-office.webp',
      alt: 'A bright open-plan office with rows of empty desks.',
    },
  },
  defeat: {
    fantasy: {
      url: '/images/static/defeat-fantasy-collapsed-crypt.webp',
      alt: 'A collapsed underground crypt with rubble beneath a broken stone arch.',
    },
    fun: {
      url: '/images/static/defeat-fun-empty-cubicles.webp',
      alt: 'An empty cubicle maze lit by one flickering fluorescent panel after hours.',
    },
  },
  epilogue: {
    fantasy: {
      url: '/images/static/epilogue-fantasy-vault-dawn.webp',
      alt: 'A stone vault opening toward a pale dawn sky.',
    },
    fun: {
      url: '/images/static/epilogue-fun-rooftop-sunset.webp',
      alt: 'An empty office rooftop terrace above a city at sunset.',
    },
  },
};

/**
 * Pick the committed art for a fixed screen. Landing is always presented in
 * the fantasy frame, so it deliberately ignores the current mode.
 */
export function staticScreenArt(
  screen: StaticScreen,
  mode: GameMode,
): ScreenArt | null {
  const art = ART[screen];
  if (screen === 'landing') {
    return art.fantasy ?? null;
  }
  return art[mode] ?? art.fantasy ?? null;
}
