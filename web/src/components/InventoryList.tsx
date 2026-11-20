import React from 'react';
import { RarityBadge } from './RarityBadge';
import type { Item } from '../types/game';

interface InventoryListProps {
  items: Item[];
  /** Body text classes for the current game mode. */
  textClassName?: string;
  /** Muted text classes for the current game mode. */
  mutedTextClassName?: string;
  /** Wrapper classes, usually for padding. */
  className?: string;
}

/**
 * The bare inventory contents, without a toggle.
 *
 * The adventure hero sheet is always expanded on wide screens, so the list
 * carries no collapse state of its own; narrow screens toggle the whole sheet.
 */
export const InventoryList: React.FC<InventoryListProps> = ({
  items,
  textClassName = '',
  mutedTextClassName = '',
  className = '',
}) => (
  <div className={`min-w-0 ${className}`.trim()}>
    {items.length === 0 ? (
      <p className={`text-sm leading-relaxed ${mutedTextClassName}`}>
        You are carrying nothing yet.
      </p>
    ) : (
      <ul className="space-y-3">
        {items.map((item) => (
          <li
            key={item.id}
            className="min-w-0 rounded-md border border-current/10 p-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className={`text-sm font-semibold break-words ${textClassName}`}>
                {item.name}
              </span>
              <RarityBadge rarity={item.rarity} label="Item" />
            </div>
            {item.description && (
              <p className={`mt-1 text-sm leading-relaxed break-words ${mutedTextClassName}`}>
                {item.description}
              </p>
            )}
          </li>
        ))}
      </ul>
    )}
  </div>
);
