import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Input } from '@/components/ui/input';
import { rarityLabel } from '../utils/rarity';
import type { Item } from '../types/game';

interface ItemAutocompleteInputProps {
  value: string;
  onChange: (value: string) => void;
  /** Called on Enter when no suggestion is active. */
  onSubmit: () => void;
  items: Item[];
  placeholder?: string;
  ariaLabel?: string;
  disabled?: boolean;
  /** Input element classes for the current game mode. */
  className?: string;
  /** Popup surface classes for the current game mode. */
  popupClassName?: string;
  /** Classes for the keyboard-active suggestion. */
  popupActiveClassName?: string;
}

const CURRENT_WORD = /[A-Za-z0-9'’-]*$/;

const currentWord = (value: string, cursor: number): string =>
  value.slice(0, cursor).match(CURRENT_WORD)?.[0] ?? '';

/** Match the typed prefix against any word in an item's name. */
const matchesPrefix = (item: Item, prefix: string): boolean =>
  item.name
    .toLowerCase()
    .split(/\s+/)
    .some((word) => word.startsWith(prefix));

/**
 * Free-text action input with autocomplete for owned items.
 *
 * Only the player's inventory is suggested, so the hints never advertise loot
 * the hero does not own. Suggestions replace the current word at the caret, and
 * Escape closes the popup without submitting the action.
 */
export const ItemAutocompleteInput: React.FC<ItemAutocompleteInputProps> = ({
  value,
  onChange,
  onSubmit,
  items,
  placeholder,
  ariaLabel = 'Describe your action',
  disabled = false,
  className = '',
  popupClassName = '',
  popupActiveClassName = '',
}) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [cursor, setCursor] = useState(value.length);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [pendingCursor, setPendingCursor] = useState<number | null>(null);
  const listId = useId();

  const prefix = useMemo(() => currentWord(value, cursor).toLowerCase(), [value, cursor]);
  const matches = useMemo(
    () => (prefix ? items.filter((item) => matchesPrefix(item, prefix)) : []),
    [items, prefix],
  );
  const isOpen = open && matches.length > 0;

  useEffect(() => {
    setActiveIndex(0);
  }, [prefix]);

  useEffect(() => {
    if (!isOpen) return;
    if (activeIndex >= matches.length) setActiveIndex(0);
  }, [isOpen, activeIndex, matches.length]);

  useEffect(() => {
    if (pendingCursor === null) return;
    inputRef.current?.setSelectionRange(pendingCursor, pendingCursor);
    setPendingCursor(null);
  }, [pendingCursor, value]);

  const insert = (item: Item) => {
    const word = currentWord(value, cursor);
    const start = cursor - word.length;
    onChange(`${value.slice(0, start)}${item.name}${value.slice(cursor)}`);
    setPendingCursor(start + item.name.length);
    setOpen(false);
  };

  const handleChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const next = event.target.value;
    const nextCursor = event.target.selectionStart ?? next.length;
    const nextPrefix = currentWord(next, nextCursor).toLowerCase();
    onChange(next);
    setCursor(nextCursor);
    setOpen(
      nextPrefix !== '' &&
        items.some((item) => matchesPrefix(item, nextPrefix)),
    );
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Escape') {
      if (isOpen) {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
      }
      return;
    }
    if (isOpen) {
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        setActiveIndex((index) => (index + 1) % matches.length);
        return;
      }
      if (event.key === 'ArrowUp') {
        event.preventDefault();
        setActiveIndex((index) => (index - 1 + matches.length) % matches.length);
        return;
      }
      if (event.key === 'Enter') {
        event.preventDefault();
        insert(matches[activeIndex]);
        return;
      }
    }
    if (event.key === 'Enter') {
      event.preventDefault();
      onSubmit();
    }
  };

  return (
    <div className="relative min-w-0 flex-1">
      <Input
        ref={inputRef}
        type="text"
        role="combobox"
        aria-label={ariaLabel}
        aria-expanded={isOpen}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={
          isOpen ? `${listId}-${activeIndex}` : undefined
        }
        placeholder={placeholder}
        value={value}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        onSelect={(event) => setCursor(event.currentTarget.selectionStart ?? 0)}
        onBlur={() => setOpen(false)}
        disabled={disabled}
        className={`w-full ${className}`.trim()}
      />
      {isOpen && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Owned items"
          className={`absolute left-0 right-0 z-20 mt-1 max-h-56 overflow-y-auto rounded-md border shadow-md ${
            popupClassName || 'bg-popover text-popover-foreground'
          }`}
          onMouseDown={(event) => event.preventDefault()}
        >
          {matches.map((item, index) => (
            <li
              key={item.id}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === activeIndex}
              className={`flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm ${
                index === activeIndex
                  ? popupActiveClassName || 'bg-accent text-accent-foreground'
                  : ''
              }`}
              onMouseEnter={() => setActiveIndex(index)}
              onClick={() => insert(item)}
            >
              <span className="break-words">{item.name}</span>
              <span className="text-xs uppercase tracking-wide opacity-70">
                {rarityLabel(item.rarity)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
