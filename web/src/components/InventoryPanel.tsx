import React from 'react';
import { RarityBadge } from './RarityBadge';
import type { Item } from '../types/game';

interface InventoryPanelProps {
  items: Item[];
  /** Card classes for the current game mode. */
  className?: string;
  /** Body text classes for the current game mode. */
  textClassName?: string;
  /** Muted text classes for the current game mode. */
  mutedTextClassName?: string;
}

/**
 * Collapsible inventory list for the adventure screen.
 *
 * The panel sits in normal document flow, so expanding it pushes content down
 * instead of covering it. It renders after the action controls so the free-text
 * input stays on screen at small viewport sizes. A native `details` element
 * keeps the toggle keyboard-accessible without extra state.
 */
export const InventoryPanel: React.FC<InventoryPanelProps> = ({
  items,
  className = '',
  textClassName = '',
  mutedTextClassName = '',
}) => (
  <details className={`group min-w-0 rounded-lg border shadow-lg ${className}`.trim()}>
    <summary
      className={`flex cursor-pointer list-none items-center justify-between gap-2 p-4 text-sm font-semibold [&::-webkit-details-marker]:hidden ${textClassName}`}
    >
      <span>
        Inventory ({items.length})
      </span>
      <span
        aria-hidden="true"
        className="transition-transform duration-200 group-open:rotate-180 motion-reduce:transition-none"
      >
        ▾
      </span>
    </summary>
    <div className="min-w-0 px-4 pb-4">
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
  </details>
);
