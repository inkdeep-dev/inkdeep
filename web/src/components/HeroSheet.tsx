import React, { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { InventoryList } from './InventoryList';
import { RulesDialog } from './RulesDialog';
import { StatBlock } from './StatBlock';
import type { GameTheme } from '../theme/gameTheme';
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
  /** Border colour classes for the inventory rows. */
  dividerClassName?: string;
  /** Theme tokens for the current mode, used by the ability readout. */
  theme?: GameTheme;
  /** Use one usable item; resolves false when the server rejects it. */
  onUseItem?: (itemId: string) => Promise<boolean> | void;
  /** False while the run is over or another action is in flight. */
  canUseItems?: boolean;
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
  dividerClassName = '',
  theme,
  onUseItem,
  canUseItems = true,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentId = React.useId();

  return (
    <div className={`min-w-0 rounded-sm ${cardClassName}`.trim()}>
      <button
        type="button"
        aria-expanded={isOpen}
        aria-controls={contentId}
        onClick={() => setIsOpen((open) => !open)}
        className={`flex w-full cursor-pointer items-center justify-between gap-2 px-4 py-3 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-current lg:hidden ${textClassName}`}
      >
        <span>Hero sheet</span>
        <ChevronDown
          aria-hidden="true"
          strokeWidth={1.75}
          className={`h-4 w-4 shrink-0 transition-transform duration-200 motion-reduce:transition-none ${
            isOpen ? 'rotate-180' : ''
          }`}
        />
      </button>
      <div
        id={contentId}
        className={`${isOpen ? 'block' : 'hidden'} space-y-5 p-4 lg:block`}
      >
        {stats && (
          <section className="min-w-0 space-y-2.5">
            <div className="flex items-center gap-2">
              <h3
                className={`text-[10px] font-medium uppercase tracking-[0.22em] ${mutedTextClassName}`}
              >
                Ability scores
              </h3>
              <span
                aria-hidden="true"
                className={`h-0 flex-1 border-t ${dividerClassName}`}
              />
            </div>
            <StatBlock
              stats={stats}
              className={textClassName}
              layoutClassName="grid-cols-2"
              theme={theme}
            />
            {theme && (
              <div className="flex justify-end">
                <RulesDialog theme={theme} />
              </div>
            )}
          </section>
        )}
        <section className="min-w-0 space-y-2.5">
          <div className="flex items-center gap-2">
            <h3
              className={`text-[10px] font-medium uppercase tracking-[0.22em] ${mutedTextClassName}`}
            >
              Inventory ({items.length})
            </h3>
            <span
              aria-hidden="true"
              className={`h-0 flex-1 border-t ${dividerClassName}`}
            />
          </div>
          <InventoryList
            items={items}
            textClassName={textClassName}
            mutedTextClassName={mutedTextClassName}
            dividerClassName={dividerClassName}
            onUseItem={onUseItem}
            canUseItems={canUseItems}
            actionClassName={theme?.cta}
          />
        </section>
      </div>
    </div>
  );
};
