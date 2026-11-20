import type { Rarity } from '../types/game';

interface RarityStyle {
  label: string;
  classes: string;
}

/**
 * Rarity presentation shared by encounter badges and inventory items.
 *
 * Each rarity keeps its own accent colour, but the label carries the meaning:
 * the badge text never relies on colour alone.
 */
const RARITY_STYLES: Record<Rarity, RarityStyle> = {
  common: {
    label: 'Common',
    classes: 'border-slate-500/60 bg-slate-500/15',
  },
  uncommon: {
    label: 'Uncommon',
    classes: 'border-emerald-500/60 bg-emerald-500/15',
  },
  rare: {
    label: 'Rare',
    classes: 'border-sky-500/60 bg-sky-500/15',
  },
  epic: {
    label: 'Epic',
    classes: 'border-violet-500/60 bg-violet-500/15',
  },
  legendary: {
    label: 'Legendary',
    classes: 'border-amber-500/70 bg-amber-500/15',
  },
};

/** Human-readable name for a rarity. Unknown values fall back to `Common`. */
export const rarityLabel = (rarity: Rarity | null | undefined): string =>
  (rarity && RARITY_STYLES[rarity]?.label) || RARITY_STYLES.common.label;

/** Border and tint classes for a rarity. Unknown values fall back to `Common`. */
export const rarityClasses = (rarity: Rarity | null | undefined): string =>
  (rarity && RARITY_STYLES[rarity]?.classes) || RARITY_STYLES.common.classes;
