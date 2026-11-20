import React, { useState } from 'react';
import { InventoryList } from './InventoryList';
import { StatBlock } from './StatBlock';
import type { Item, Stats } from '../types/game';

interface HeroSheetProps {
  /** Ability scores for the chosen hero, or null before one is selected. */
  stats?: Stats | null;
  items: Item[];
  /** Surface and border classes for the current game mode. */
  cardClassName?: string;
  /** Body text classes for the current game mode. */
  textClassName?: string;
  /** Muted text classes for the current game mode. */
  mutedTextClassName?: string;
}

/**
 * The hero's ability scores and inventory in one panel.
 *
 * On wide screens the panel is always expanded and sits in the adventure
 * sidebar. Below `lg`, both sections collapse behind a single `Hero sheet`
 * button that starts closed, so the encounter and its actions stay above the
 * fold. The button uses `aria-expanded` and `aria-controls` rather than a
 * `details` element, because browsers hide closed `details` content even when
 * a media query asks for it to be shown.
 */
export const HeroSheet: React.FC<HeroSheetProps> = ({
  stats,
  items,
  cardClassName = '',
  textClassName = '',
  mutedTextClassName = '',
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentId = React.useId();

  return (
    <div className={`min-w-0 rounded-lg border shadow-lg ${cardClassName}`.trim()}>
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={contentId}
        onClick={() => setIsOpen((open) => !open)}
        className={`flex w-full cursor-pointer items-center justify-between gap-2 px-4 py-3 text-sm font-semibold lg:hidden ${textClassName}`}
      >
        <span>Hero sheet</span>
        <span
          aria-hidden="true"
          className={`transition-transform duration-200 motion-reduce:transition-none ${
            isOpen ? 'rotate-180' : ''
          }`}
        >
          ▾
        </span>
      </button>
      <div
        id={contentId}
        className={`${isOpen ? 'block' : 'hidden'} space-y-4 p-4 lg:block`}
      >
        {stats && (
          <section className="min-w-0 space-y-2">
            <h3 className={`text-xs font-semibold uppercase tracking-wide ${mutedTextClassName}`}>
              Ability scores
            </h3>
            <StatBlock stats={stats} className={textClassName} layoutClassName="grid-cols-2" />
          </section>
        )}
        <section className="min-w-0 space-y-2">
          <h3 className={`text-xs font-semibold uppercase tracking-wide ${mutedTextClassName}`}>
            Inventory ({items.length})
          </h3>
          <InventoryList
            items={items}
            textClassName={textClassName}
            mutedTextClassName={mutedTextClassName}
          />
        </section>
      </div>
    </div>
  );
};
