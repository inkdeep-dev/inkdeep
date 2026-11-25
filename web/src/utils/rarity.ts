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
    classes: 'border-[#8d8579]/45 bg-[#8d8579]/10',
  },
  uncommon: {
    label: 'Uncommon',
    classes: 'border-[#6f8f6a]/50 bg-[#6f8f6a]/12',
  },
  rare: {
    label: 'Rare',
    classes: 'border-[#7f95a8]/50 bg-[#7f95a8]/12',
  },
  epic: {
    label: 'Epic',
    classes: 'border-[#9b7fb0]/50 bg-[#9b7fb0]/12',
  },
  legendary: {
    label: 'Legendary',
    classes: 'border-[#c9a86a]/60 bg-[#c9a86a]/12',
  },
};

/** Human-readable name for a rarity. Unknown values fall back to `Common`. */
export const rarityLabel = (rarity: Rarity | null | undefined): string =>
  (rarity && RARITY_STYLES[rarity]?.label) || RARITY_STYLES.common.label;

/** Border and tint classes for a rarity. Unknown values fall back to `Common`. */
export const rarityClasses = (rarity: Rarity | null | undefined): string =>
  (rarity && RARITY_STYLES[rarity]?.classes) || RARITY_STYLES.common.classes;
