import type { GameMode } from '../types/game';

/**
 * Shared editorial tokens for the game shell.
 *
 * Fantasy is warm ivory on charcoal with an antique-gold accent. Fun mode keeps
 * its light parchment identity but uses the same restrained structure. Every
 * screen draws its classes from here, so the modes and the fixed screens cannot
 * drift apart.
 */
export interface GameTheme {
  /** Page gradient behind the committed art. */
  bg: string;
  /** Body font for the screen. */
  sans: string;
  /** Display font for headings. */
  display: string;
  text: string;
  muted: string;
  modifier: string;
  accent: string;
  rule: string;
  /** Interactive card that lifts on hover (hero selection). */
  card: string;
  /** Static panel surface for content and drawers. */
  panel: string;
  divider: string;
  tick: string;
  highestEdge: string;
  highestRule: string;
  highestScore: string;
  mark: string;
  sigil: string;
  /** Primary action: outlined gold that tints on hover. */
  cta: string;
  /** Secondary control: a quiet outline. */
  secondary: string;
  /** Special "second chance" action, such as rerolling a failed check. */
  reroll: string;
  /** Selected state for a segmented control. */
  selected: string;
  /** Text field surface. */
  field: string;
  /** Quiet bar that groups the top status indicators. */
  hud: string;
  /** Quiet control that sits inside the HUD bar. */
  hudControl: string;
  /** Suggested-action card: a restrained surface that warms on hover. */
  action: string;
  /** Long-form narrative set in the display face, like a page of a book. */
  narrative: string;
  /** Muted-gold metadata, such as the ability an action checks. */
  meta: string;
  /** Quiet inline link: muted, accenting on hover and focus. */
  link: string;
  /** Fill and track of the slim floor-progress bar. */
  progressFill: string;
  progressTrack: string;
  /** Landing demo vigil: the wax of a candle and its flame. */
  vigilWax: string;
  vigilFlame: string;
  /** Popup surface for autocomplete suggestions. */
  popup: string;
  /** Keyboard-active row inside a popup. */
  popupActive: string;
  /** Loading ring: a faint track with a bright top edge. */
  spinner: string;
  /** Screen-local radial scrim over the committed art. */
  scrim: string;
  notice: string;
  success: string;
  setback: string;
  error: string;
  damage: string;
  /** Critical health: a warning tone that still belongs to the palette. */
  critical: string;
}

const FANTASY_THEME: GameTheme = {
  bg: 'bg-fantasy-gradient',
  sans: 'editorial-sans',
  display: 'editorial-serif',
  text: 'text-[#f1e9dc]',
  muted: 'text-[#a8a2b8]',
  modifier: 'text-[#bdb7c6]',
  accent: 'text-[#c9a86a]',
  rule: 'bg-[#c9a86a]/60',
  card:
    'border border-white/[0.06] bg-[#191417]/95 transition-[background-color,border-color,transform,box-shadow] duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:-translate-y-0.5 [@media(hover:hover)]:hover:border-[#c9a86a]/35 [@media(hover:hover)]:hover:bg-[#1d171a] [@media(hover:hover)]:hover:shadow-[0_4px_16px_-10px_rgba(0,0,0,0.55)] ' +
    'focus-within:border-[#c9a86a]/45 focus-within:bg-[#1c1619] focus-within:shadow-[0_4px_16px_-10px_rgba(0,0,0,0.55)]',
  panel: 'border border-white/[0.06] bg-[#191417]/95',
  divider: 'border-white/10',
  tick: 'bg-white/15',
  highestEdge: 'before:bg-[#c9a86a]/70',
  highestRule: 'bg-[#c9a86a]/50',
  highestScore:
    'text-[#c9a86a] transition-colors duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/card:text-[#dcc08a]',
  mark:
    'text-[#c9a86a]/75 transition-colors duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/card:text-[#c9a86a]',
  sigil:
    'border-white/[0.18] transition-colors duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/card:border-[#c9a86a]/50',
  cta:
    'border-[#c9a86a]/40 text-[#d9bd86] ' +
    // The plain hover utilities replace the shadcn outline variant's accent
    // hover, so a tap on a touch screen does not flash a light pill. The
    // media-scoped tint below wins whenever real hover is available.
    'hover:bg-transparent hover:text-inherit ' +
    '[@media(hover:hover)]:hover:border-[#c9a86a]/70 [@media(hover:hover)]:hover:bg-[#c9a86a]/10 [@media(hover:hover)]:hover:text-[#f1e9dc] ' +
    'active:translate-y-px active:bg-[#c9a86a]/15 active:text-[#f1e9dc] ' +
    'focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  secondary:
    'border-white/15 text-[#d8d2c6] hover:bg-transparent hover:text-inherit ' +
    '[@media(hover:hover)]:hover:border-[#c9a86a]/60 [@media(hover:hover)]:hover:bg-white/[0.05] ' +
    '[@media(hover:hover)]:hover:text-[#f1e9dc] focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  reroll:
    'border-[#c9a86a]/60 bg-[#c9a86a]/[0.14] text-[#f6edd9] hover:bg-transparent hover:text-inherit ' +
    'transition-[background-color,border-color,transform] duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:border-[#c9a86a]/90 [@media(hover:hover)]:hover:bg-[#c9a86a]/[0.2] ' +
    '[@media(hover:hover)]:hover:text-[#fff8e9] active:translate-y-px active:bg-[#c9a86a]/[0.25] ' +
    'focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  selected: 'border-[#c9a86a]/70 bg-[#c9a86a]/10 text-[#f1e9dc] hover:bg-[#c9a86a]/10',
  field:
    'border-white/15 bg-white/[0.04] text-[#f1e9dc] placeholder:text-[#a8a2b8]/70 ' +
    'focus-visible:border-[#c9a86a]/60 focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  hud: 'border border-white/[0.06] bg-[#141013]/80',
  hudControl:
    'h-auto rounded-none border-0 bg-transparent px-3 py-2 text-[10px] font-medium uppercase tracking-[0.18em] text-[#d8d2c6] shadow-none ' +
    'hover:bg-transparent hover:text-inherit ' +
    '[@media(hover:hover)]:hover:bg-white/[0.05] [@media(hover:hover)]:hover:text-[#f1e9dc] ' +
    'active:bg-white/[0.07] focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  action:
    'border border-white/[0.07] bg-white/[0.02] transition-[background-color,border-color,transform] duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:-translate-y-px [@media(hover:hover)]:hover:border-[#c9a86a]/40 [@media(hover:hover)]:hover:bg-[#c9a86a]/[0.06] ' +
    'active:translate-y-0 active:bg-[#c9a86a]/[0.09] focus-visible:border-[#c9a86a]/50 focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  narrative: 'editorial-serif text-[1.0625rem] leading-[1.8] tracking-[0.004em] sm:text-[1.1875rem]',
  meta: 'text-[#b09259]',
  link:
    'text-[#a8a2b8] underline decoration-[#c9a86a]/35 underline-offset-[0.2em] transition-colors duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:text-[#c9a86a] [@media(hover:hover)]:hover:decoration-[#c9a86a]/70 ' +
    'focus-visible:text-[#c9a86a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#c9a86a] focus-visible:ring-offset-0',
  progressFill: 'bg-[#c9a86a]/70',
  progressTrack: 'bg-white/[0.1]',
  vigilWax:
    'bg-[linear-gradient(to_bottom,rgba(238,215,175,0.54),rgba(150,116,64,0.24))]',
  vigilFlame:
    'bg-[radial-gradient(ellipse_at_50%_78%,#fff3d6,#e0c48e_38%,#c9a86a_72%,rgba(201,168,106,0)_100%)]',
  popup: 'border-white/10 bg-[#191417] text-[#f1e9dc]',
  popupActive: 'bg-[#c9a86a]/10 text-[#f1e9dc]',
  spinner: 'border border-[#c9a86a]/20 border-t-[#c9a86a]/70',
  scrim:
    'bg-[radial-gradient(ellipse_65%_50%_at_50%_30%,rgba(201,168,106,0.07),transparent_72%),radial-gradient(ellipse_90%_70%_at_50%_45%,rgba(9,8,13,0.22),rgba(9,8,13,0.5)_100%)]',
  notice: 'border-[#c9a86a]/25 bg-[#c9a86a]/[0.05] text-[#e7dfd2]',
  success: 'border-emerald-400/25 bg-emerald-400/[0.07] text-[#e7dfd2]',
  setback: 'border-[#c9a86a]/30 bg-[#c9a86a]/[0.06] text-[#e7dfd2]',
  error: 'border-red-400/30 bg-red-400/[0.07] text-[#e7dfd2]',
  damage: 'text-[#e0b978]',
  critical: 'text-[#e0917f]',
};

const FUN_THEME: GameTheme = {
  bg: 'bg-fun-gradient',
  sans: 'fun-font',
  display: 'fun-font',
  text: 'text-[#3b342c]',
  muted: 'text-[#6b6255]',
  modifier: 'text-[#554d41]',
  accent: 'text-[#8a5a12]',
  rule: 'bg-[#8a5a12]/40',
  card:
    'border border-black/[0.06] bg-[#fffdf8]/85 transition-[background-color,border-color,transform,box-shadow] duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:-translate-y-0.5 [@media(hover:hover)]:hover:border-[#8a5a12]/30 [@media(hover:hover)]:hover:bg-[#fffdf8] [@media(hover:hover)]:hover:shadow-[0_4px_16px_-10px_rgba(59,52,44,0.28)] ' +
    'focus-within:border-[#8a5a12]/45 focus-within:shadow-[0_4px_16px_-10px_rgba(59,52,44,0.28)]',
  panel: 'border border-black/[0.06] bg-[#fffdf8]/85',
  divider: 'border-black/10',
  tick: 'bg-black/15',
  highestEdge: 'before:bg-[#8a5a12]/60',
  highestRule: 'bg-[#8a5a12]/50',
  highestScore:
    'text-[#8a5a12] transition-colors duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/card:text-[#a06a16]',
  mark:
    'text-[#8a5a12]/70 transition-colors duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/card:text-[#8a5a12]',
  sigil:
    'border-black/[0.16] transition-colors duration-200 motion-reduce:transition-none [@media(hover:hover)]:group-hover/card:border-[#8a5a12]/45',
  cta:
    'border-[#8a5a12]/40 text-[#7a4d0b] hover:bg-transparent hover:text-inherit ' +
    '[@media(hover:hover)]:hover:border-[#8a5a12]/70 [@media(hover:hover)]:hover:bg-[#8a5a12]/10 [@media(hover:hover)]:hover:text-[#3b342c] ' +
    'active:translate-y-px active:bg-[#8a5a12]/15 active:text-[#3b342c] ' +
    'focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  secondary:
    'border-black/15 text-[#3b342c] hover:bg-transparent hover:text-inherit ' +
    '[@media(hover:hover)]:hover:border-[#8a5a12]/50 [@media(hover:hover)]:hover:bg-white/40 ' +
    'focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  reroll:
    'border-[#8a5a12]/55 bg-[#8a5a12]/[0.12] text-[#5c3a08] hover:bg-transparent hover:text-inherit ' +
    'transition-[background-color,border-color,transform] duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:border-[#8a5a12]/80 [@media(hover:hover)]:hover:bg-[#8a5a12]/[0.18] ' +
    '[@media(hover:hover)]:hover:text-[#3b342c] active:translate-y-px active:bg-[#8a5a12]/[0.2] ' +
    'focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  selected: 'border-[#8a5a12]/70 bg-[#8a5a12]/10 text-[#3b342c] hover:bg-[#8a5a12]/10',
  field:
    'border-black/15 bg-white/70 text-[#3b342c] placeholder:text-[#6b6255]/70 ' +
    'focus-visible:border-[#8a5a12]/60 focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  hud: 'border border-black/[0.07] bg-[#fffdf8]/80',
  hudControl:
    'h-auto rounded-none border-0 bg-transparent px-3 py-2 text-[10px] font-medium uppercase tracking-[0.18em] text-[#3b342c] shadow-none ' +
    'hover:bg-transparent hover:text-inherit ' +
    '[@media(hover:hover)]:hover:bg-[#8a5a12]/[0.06] [@media(hover:hover)]:hover:text-[#3b342c] ' +
    'active:bg-[#8a5a12]/10 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  action:
    'border border-black/[0.08] bg-white/35 transition-[background-color,border-color,transform] duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:-translate-y-px [@media(hover:hover)]:hover:border-[#8a5a12]/35 [@media(hover:hover)]:hover:bg-[#8a5a12]/[0.06] ' +
    'active:translate-y-0 active:bg-[#8a5a12]/[0.09] focus-visible:border-[#8a5a12]/50 focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  narrative: 'fun-font text-base leading-[1.75] sm:text-lg',
  meta: 'text-[#8a5a12]/85',
  link:
    'text-[#6b6255] underline decoration-[#8a5a12]/30 underline-offset-[0.2em] transition-colors duration-200 ease-out motion-reduce:transition-none ' +
    '[@media(hover:hover)]:hover:text-[#8a5a12] [@media(hover:hover)]:hover:decoration-[#8a5a12]/60 ' +
    'focus-visible:text-[#8a5a12] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#8a5a12] focus-visible:ring-offset-0',
  progressFill: 'bg-[#8a5a12]/65',
  progressTrack: 'bg-black/[0.1]',
  vigilWax: 'bg-[#3b342c]/25',
  vigilFlame:
    'bg-[radial-gradient(ellipse_at_50%_75%,#c98b2a,#8a5a12_62%,transparent_100%)]',
  popup: 'border-black/10 bg-[#fffdf8] text-[#3b342c]',
  popupActive: 'bg-[#8a5a12]/10 text-[#3b342c]',
  spinner: 'border-2 border-[#8a5a12]/25 border-t-[#8a5a12]',
  scrim:
    'bg-[radial-gradient(ellipse_80%_65%_at_50%_35%,rgba(255,253,248,0.12),transparent_72%)]',
  notice: 'border-[#8a5a12]/30 bg-white/40 text-[#3b342c]',
  success: 'border-emerald-600/30 bg-emerald-500/10 text-[#3b342c]',
  setback: 'border-[#8a5a12]/30 bg-[#8a5a12]/[0.07] text-[#3b342c]',
  error: 'border-red-500/30 bg-red-500/10 text-[#3b342c]',
  damage: 'text-[#8a5a12]',
  critical: 'text-[#a8412f]',
};

/** Pick the shared tokens for a game mode. */
export const gameTheme = (mode: GameMode): GameTheme =>
  mode === 'fantasy' ? FANTASY_THEME : FUN_THEME;
