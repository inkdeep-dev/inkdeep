import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Coins, Store, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { CoinIndicator } from './CoinIndicator';
import { RarityBadge } from './RarityBadge';
import type { ShopItem } from '../types/game';

interface ShopDrawerProps {
  /** The static catalog from the game state. */
  items: ShopItem[];
  /** Current balance, shown inside the drawer. */
  coins?: number;
  /** Buy one item. Resolves false when the server rejects the purchase. */
  onPurchase: (itemId: string) => Promise<boolean>;
  /** Disable purchases once the run has ended. */
  disabled?: boolean;
  /** Panel classes for the current game mode. */
  className?: string;
  /** Text classes for the current game mode. */
  textClassName?: string;
  /** Muted text classes for the current game mode. */
  mutedTextClassName?: string;
  /** Trigger button classes for the current game mode. */
  buttonClassName?: string;
  /** Primary action classes (Buy, Confirm) for the current game mode. */
  actionClassName?: string;
  /** Quiet action classes (Cancel, Owned) for the current game mode. */
  cancelClassName?: string;
  /** Border colour classes for the panel and its item rows. */
  dividerClassName?: string;
  /** Purchase-succeeded banner classes. */
  successClassName?: string;
  /** Purchase-failed banner classes. */
  errorClassName?: string;
}

interface ShopMessage {
  kind: 'success' | 'error';
  text: string;
}

/**
 * Slide-in shop opened from the adventure screen.
 *
 * The catalog is server-owned, so the drawer only decides what the player can
 * do: unique goods already bought are marked as owned, unaffordable entries
 * stay disabled, and every purchase asks for confirmation before it is sent.
 * A ref guards the request itself, so a double click cannot buy twice while the
 * first request is still in flight.
 */
export const ShopDrawer: React.FC<ShopDrawerProps> = ({
  items,
  coins = 0,
  onPurchase,
  disabled = false,
  className = '',
  textClassName = '',
  mutedTextClassName = '',
  buttonClassName = '',
  actionClassName = '',
  cancelClassName = '',
  dividerClassName = 'border-border',
  successClassName = 'border-emerald-500/40 bg-emerald-500/10',
  errorClassName = 'border-red-500/40 bg-red-500/10',
}) => {
  const [open, setOpen] = useState(false);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [message, setMessage] = useState<ShopMessage | null>(null);
  const pending = useRef(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLElement | null>(null);

  const close = useCallback(() => {
    setOpen(false);
    setConfirmingId(null);
    setMessage(null);
    triggerRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close();
      if (event.key !== 'Tab') return;
      const focusable = drawerRef.current?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable?.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [open, close]);

  const buy = async (item: ShopItem) => {
    if (pending.current || disabled) return;
    pending.current = true;
    setPendingId(item.id);
    setMessage(null);

    try {
      const bought = await onPurchase(item.id);
      setMessage(
        bought
          ? { kind: 'success', text: `${item.name} was added to your inventory.` }
          : { kind: 'error', text: `${item.name} could not be bought.` },
      );
    } finally {
      pending.current = false;
      setPendingId(null);
      setConfirmingId(null);
    }
  };

  return (
    <>
      <Button
        ref={triggerRef}
        type="button"
        variant="outline"
        size="sm"
        data-testid="shop-trigger"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen(true)}
        className={buttonClassName}
      >
        <Store aria-hidden="true" strokeWidth={1.5} className="h-3.5 w-3.5 opacity-70" />
        Shop
      </Button>

      {open && (
        <div className="fixed inset-0 z-50">
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-black/60"
            onClick={close}
          />
          <aside
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="shop-title"
            data-testid="shop-drawer"
            className={`absolute inset-y-0 right-0 flex w-full max-w-md flex-col gap-4 overflow-y-auto border-l p-4 shadow-[0_16px_40px_-24px_rgba(0,0,0,0.8)] ${dividerClassName} ${className}`.trim()}
          >
            <div className="flex items-center justify-between gap-2">
              <h2 id="shop-title" className={`text-lg font-medium uppercase tracking-[0.2em] ${textClassName}`.trim()}>
                Shop
              </h2>
              <Button
                ref={closeRef}
                type="button"
                variant="ghost"
                size="sm"
                onClick={close}
                className={textClassName}
                aria-label="Close shop"
              >
                <span aria-hidden="true">
                  <X strokeWidth={1.75} className="h-4 w-4" />
                </span>
              </Button>
            </div>

            <CoinIndicator
              coins={coins}
              className={`self-start ${textClassName}`.trim()}
              pillClassName=""
            />

            {items.length === 0 ? (
              <p className={`text-sm ${mutedTextClassName}`.trim()}>
                The shop has nothing in stock.
              </p>
            ) : (
              <ul className="space-y-3">
                {items.map((item) => {
                  const owned = item.unique && item.owned;
                  const affordable = coins >= item.price;
                  const isConfirming = confirmingId === item.id;
                  const isPending = pendingId === item.id;

                  return (
                    <li
                      key={item.id}
                      data-testid="shop-item"
                      data-owned={owned}
                      data-affordable={affordable}
                      className={`rounded-sm border p-3 ${dividerClassName} ${mutedTextClassName}`.trim()}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <h3 className={`font-semibold ${textClassName}`.trim()}>
                          {item.name}
                        </h3>
                        <RarityBadge rarity={item.rarity} label="Item" />
                      </div>
                      {item.description && (
                        <p className={`mt-1 text-sm ${textClassName}`.trim()}>
                          {item.description}
                        </p>
                      )}

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                        <p className={`text-sm font-semibold ${textClassName}`.trim()}>
                          <Coins
                            aria-hidden="true"
                            strokeWidth={1.5}
                            className="mr-1 inline h-4 w-4 align-[-3px] opacity-80"
                          />
                          <span data-testid="shop-price">{item.price}</span>
                          <span className="sr-only"> coins</span>
                        </p>

                        {owned ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled
                            className={`rounded-sm ${cancelClassName}`.trim()}
                          >
                            Owned
                          </Button>
                        ) : isConfirming ? (
                          <div className="flex flex-wrap items-center gap-2">
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isPending}
                              onClick={() => void buy(item)}
                              className={`rounded-sm ${actionClassName}`.trim()}
                            >
                              {isPending ? 'Buying...' : 'Confirm'}
                            </Button>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isPending}
                              onClick={() => setConfirmingId(null)}
                              className={`rounded-sm ${cancelClassName}`.trim()}
                            >
                              Cancel
                            </Button>
                          </div>
                        ) : (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={disabled || !affordable}
                            title={
                              disabled
                                ? 'The adventure is complete'
                                : affordable
                                  ? undefined
                                  : 'Not enough coins'
                            }
                            onClick={() => setConfirmingId(item.id)}
                            className={`rounded-sm ${actionClassName}`.trim()}
                          >
                            Buy
                            {disabled ? (
                              <span className="sr-only"> (adventure complete)</span>
                            ) : (
                              !affordable && (
                                <span className="sr-only"> (not enough coins)</span>
                              )
                            )}
                          </Button>
                        )}
                      </div>

                      {isConfirming && (
                        <p className={`mt-2 text-sm ${textClassName}`.trim()}>
                          Buy {item.name} for {item.price} coins?
                        </p>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}

            {message && (
              <p
                role={message.kind === 'error' ? 'alert' : 'status'}
                data-testid="shop-message"
                className={`rounded-sm border p-3 text-sm ${
                  message.kind === 'success' ? successClassName : errorClassName
                } ${textClassName}`.trim()}
              >
                {message.text}
              </p>
            )}
          </aside>
        </div>
      )}
    </>
  );
};
