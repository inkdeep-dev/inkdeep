import React, { useState } from 'react';
import { Gem, ScrollText, Sword, Wrench, type LucideIcon } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { RarityBadge } from './RarityBadge';
import type { Item, ItemKind } from '../types/game';

interface InventoryListProps {
  items: Item[];
  /** Body text classes for the current game mode. */
  textClassName?: string;
  /** Muted text classes for the current game mode. */
  mutedTextClassName?: string;
  /** Wrapper classes, usually for padding. */
  className?: string;
  /** Border colour classes for each row. */
  dividerClassName?: string;
  /** Use one usable item; resolves false when the server rejects it. */
  onUseItem?: (itemId: string) => Promise<boolean> | void;
  /** False while the run is over or another action is in flight. */
  canUseItems?: boolean;
  /** Action classes for the Use control. */
  actionClassName?: string;
}

/** Decorative glyph per item kind, hidden from assistive technology. */
const ITEM_ICONS: Record<ItemKind, LucideIcon> = {
  tool: Wrench,
  weapon: Sword,
  scroll: ScrollText,
  treasure: Gem,
};

/**
 * The bare inventory contents, without a toggle.
 *
 * Rows read as journal entries: a small line icon, the item name, and its
 * rarity above the description, separated by quiet rules instead of bordered
 * cards. The adventure hero sheet is always expanded on wide screens, so the
 * list carries no collapse state of its own.
 */
export const InventoryList: React.FC<InventoryListProps> = ({
  items,
  textClassName = '',
  mutedTextClassName = '',
  className = '',
  dividerClassName = '',
  onUseItem,
  canUseItems = true,
  actionClassName = '',
}) => {
  const [pendingId, setPendingId] = useState<string | null>(null);

  const use = async (itemId: string) => {
    if (!onUseItem || pendingId || !canUseItems) return;
    setPendingId(itemId);
    try {
      await onUseItem(itemId);
    } finally {
      setPendingId(null);
    }
  };

  return (
    <div className={`min-w-0 ${className}`.trim()}>
      {items.length === 0 ? (
        <p className={`text-sm leading-relaxed ${mutedTextClassName}`}>
          You are carrying nothing yet.
        </p>
      ) : (
        <ul className="min-w-0">
          {items.map((item) => {
            const Icon = ITEM_ICONS[item.kind] ?? Gem;
            const isPending = pendingId === item.id;

            return (
              <li
                key={item.id}
                className={`flex min-w-0 gap-2.5 border-b py-2.5 first:pt-0 last:border-b-0 last:pb-0 ${dividerClassName}`.trim()}
              >
                <Icon
                  aria-hidden="true"
                  strokeWidth={1.5}
                  className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${mutedTextClassName}`}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                    <span
                      className={`min-w-0 break-words text-sm font-medium leading-snug ${textClassName}`}
                    >
                      {item.name}
                    </span>
                    <RarityBadge
                      rarity={item.rarity}
                      label="Item"
                      className={textClassName}
                    />
                  </div>
                  {item.description && (
                    <p
                      className={`mt-0.5 break-words text-xs leading-relaxed ${mutedTextClassName}`}
                    >
                      {item.description}
                    </p>
                  )}
                  {item.usable && onUseItem && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={!canUseItems || isPending}
                      aria-label={`Use ${item.name}`}
                      onClick={() => void use(item.id)}
                      className={`mt-1.5 h-auto rounded-sm border bg-transparent px-2.5 py-1 text-[10px] font-medium uppercase tracking-[0.14em] ${actionClassName}`.trim()}
                    >
                      {isPending ? 'Using…' : 'Use'}
                    </Button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
};
