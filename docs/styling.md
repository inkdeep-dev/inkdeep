# Styling

The enforceable companion to the visual language in [Vision](vision.md). It covers `web/src/` only; the API contract and game flow are described in [Architecture](architecture.md).

## One source of tokens

- `web/src/theme/gameTheme.ts` exports `gameTheme(mode)`, which returns the `GameTheme` object every screen and shared component styles from.
- When a surface needs a role that has no token, add a named token to `GameTheme` and both mode objects. Do not scatter new hex values through components.
- Literal colours belong in `gameTheme.ts`, the `tailwind.config.ts` backgrounds, and the screen scrims. Everywhere else uses a token.
- `LandingScreen` intentionally calls `gameTheme('fantasy')` in both modes, so the landing page stays dark. Do not make it mode-aware.
- Common roles: `bg`, `sans`/`display`, `text`/`muted`/`modifier`, `accent`/`rule`, `panel`/`card`, `hud`/`hudControl`, `action`, `cta`/`secondary`/`selected`/`reroll`/`field`, `narrative`/`meta`, `link`, `progressFill`/`progressTrack`, `vigilWax`/`vigilFlame`, and `notice`/`success`/`setback`/`error`/`damage`/`critical`.

## Palette

- Fantasy is warm ivory (`#f1e9dc`) on charcoal (`#141013`–`#191417`) with an antique-gold accent (`#c9a86a`).
- Fun is ink (`#3b342c`) on parchment (`#faf6ee`–`#ece0c9`) with a burnt-gold accent (`#8a5a12`).
- Gold is the only accent. Emerald and red appear only in the `success` and `error` tokens.
- Colour never carries meaning alone; pair it with text, a label, or ARIA.

## Interaction states

- Tailwind's `hoverOnlyWhenSupported` is off, so every hover effect is scoped: `[@media(hover:hover)]:hover:…`. Card variants use a named group (`group-hover/card`).
- A bare `hover:bg-transparent hover:text-inherit` is only there to neutralise a shadcn variant's built-in accent hover. Do not add bare `hover:` styling for new effects.
- Touch feedback uses `active:` with a small tint; cards may use `active:translate-y-0`, buttons `active:translate-y-px`. Do not scale on press.
- Focus is always visible: `focus-visible:ring-<accent> focus-visible:ring-offset-0`, or `focus-visible:border-…` on fields. Never remove an outline.
- Transitions are `duration-200 ease-out` for colour, border, and transform, and carry `motion-reduce:transition-none`. The floor-progress width may take `duration-500`. The only looping motion is the loading spinner.
- The resolved encounter stages its reveal at `300ms` per step (die, modifier, verdict, then outcome). A click, tap, or keypress reveals the final state at once, and `prefers-reduced-motion` skips the staged reveal entirely.

## Typography

- Headings use `classes.display`; body copy uses `classes.sans`. Both are mode tokens, not hard-coded font families.
- Encounter text, outcome text, and the epilogue use `classes.narrative` (17px/1.8, 19px/1.8 from `sm`). Do not restyle long-form prose per screen.
- Eyebrows and micro-labels are `text-[10px] font-medium uppercase` with `tracking-[0.18em]`–`tracking-[0.26em]`; `accent` for section eyebrows, `modifier`/`muted` for metadata.
- Ability scores are `text-2xl` with the roll bonus beneath them. Avoid one-off heading sizes; reuse the scale that already exists.

## Layout invariants

- The adventure grid is `mx-auto grid max-w-6xl gap-3 sm:gap-6 lg:grid-cols-[16rem_minmax(0,1fr)_14rem] lg:items-start xl:grid-cols-[18rem_minmax(0,1fr)_16rem]`.
- The HUD row spans all three columns and repeats the same track at `lg`, so the status bar, hero panels, and Flair rail line up. The HUD segments are `flex-1`; Start Over sits at the end of the right track.
- The hero sidebar is `lg:col-start-1 lg:row-start-2 lg:sticky lg:top-4`; the main column is `lg:col-start-2 lg:row-start-2`; the Flair rail is `lg:col-start-3 lg:row-start-2 lg:sticky lg:top-4`. Below `lg` the reading order is DOM order: hero, encounter, Flair.
- Panels use `rounded-sm` plus `classes.panel`. Do not introduce new shadow or elevation stacks for a single surface.
- The landing demo status is a shelf of candles under the primary CTA: one candle burns per eighth of the remaining share, so the count and the stated share always describe the same quantity. The shelf is `aria-hidden`; the italic serif sentence below it is the only thing announced, once, through a single `role="status"` region. It describes the shared key, so it hides while the player is on their own key — but stays visible when the pool is spent, because that is why the personal-key form opened. The provider panel keeps the exact figures in the free option’s subtitle.
- No horizontal overflow at 390px. Grid children that hold long text need `min-w-0`, and hero text uses `break-words [overflow-wrap:anywhere]`.

## Accessibility

- Status is text or ARIA first: health reads `4 / 19` with a `Health 4 of 19` label, rarity is a word, and a roll exposes its full arithmetic through the `role="group"` label (for example `d20 14 +2 = 16 vs DC 12`).
- The adventure HUD keeps the reroll budget visible for the whole run (`2 / 3` with a `Rerolls remaining: 2 of 3` label), not only while a failed check is on screen. The reroll action belongs beside the failed roll, not in a separate generic action row.
- Resource changes animate only after the server confirms them: pulse the affected HUD indicator and float a signed `+N`/`−N` receipt for health, coins, or Flair, and briefly light a newly earned Flourish pip. The receipts are `aria-hidden` and suppressed under `prefers-reduced-motion`; the indicator text stays the source of truth.
- Decorative icons and SVGs are `aria-hidden="true"`; icon-only controls need an `aria-label`.
- Keep the established hooks stable: `data-stat*`, `data-highest`, `data-rarity`, `data-affordable`, `data-owned`, `data-testid="action-grid"`, and the `aria-label`s on the hero sheet and ability scores. Tests and the frontend both depend on them.

## Icons and art

- UI icons come from `lucide-react`. Do not add emoji to chrome or controls.
- Scene art renders through `SceneBackground`; a missing scene falls back to the mode gradient rather than a broken image.
- Below `lg` the adventure header frames the active scene with the inline `SceneBackground` variant, so full-width panels cannot hide the art; from `lg` up the fixed backdrop returns. The mobile inline art carries its own stronger mode scrim because text sits directly over it.
- Do not draw narrative content as an inline SVG. The d20 badge in `RollIndicator` is the exception because the die shape is the label's visual anchor.

## Checking a visual change

- Run `pnpm --dir web test`, `pnpm --dir web lint`, and `pnpm --dir web build`.
- Playwright coverage is `web/playwright.check.config.ts`; the other configs need ports 8000, 8010, or 8080 and will not run on a shared machine.
- Screenshot each touched screen at 1280, 1024, 768, and 390 in both modes. Confirm no overflow, HUD/sidebar alignment, readable long text, and that hover feedback only appears with a real pointer.
