import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ShopDrawer } from "./ShopDrawer";
import type { ShopItem } from "../types/game";

const CATALOG: ShopItem[] = [
  {
    id: "travelers-cloak",
    name: "Traveler's Cloak",
    description: "Waxed wool that sheds rain and, if you believe the seller, arrows.",
    rarity: "common",
    kind: "tool",
    price: 10,
    unique: true,
    owned: false,
  },
  {
    id: "healing-draught",
    name: "Healing Draught",
    description: "A bitter tonic that tastes faintly of pine.",
    rarity: "common",
    kind: "treasure",
    price: 10,
    unique: false,
    owned: false,
  },
  {
    id: "crown-of-tides",
    name: "Crown of Tides",
    description: "Salt-crusted gold that remembers every coast it has seen.",
    rarity: "legendary",
    kind: "treasure",
    price: 100,
    unique: true,
    owned: false,
  },
];

interface Overrides {
  items?: ShopItem[];
  coins?: number;
  onPurchase?: (itemId: string) => Promise<boolean>;
  disabled?: boolean;
}

const renderDrawer = ({
  items = CATALOG,
  coins = 15,
  onPurchase,
  disabled = false,
}: Overrides = {}) => {
  const buy = onPurchase ?? vi.fn().mockResolvedValue(true);
  render(
    <ShopDrawer items={items} coins={coins} onPurchase={buy} disabled={disabled} />,
  );
  fireEvent.click(screen.getByTestId("shop-trigger"));
  return { onPurchase: buy };
};

const itemCard = (name: string): HTMLElement => {
  const card = screen.getByText(name).closest('[data-testid="shop-item"]');
  if (!(card instanceof HTMLElement)) {
    throw new Error(`No shop card found for ${name}`);
  }
  return card;
};

const deferred = <T,>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
};

describe("ShopDrawer", () => {
  it("starts closed and opens from the trigger", () => {
    render(<ShopDrawer items={CATALOG} coins={15} onPurchase={vi.fn()} />);

    const trigger = screen.getByTestId("shop-trigger");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(trigger);

    expect(screen.getByRole("dialog")).toBeVisible();
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("heading", { name: "Shop" })).toBeVisible();
  });

  it("lists the catalog with prices and rarity labels", () => {
    renderDrawer();

    for (const item of CATALOG) {
      expect(screen.getByText(item.name)).toBeVisible();
    }

    const cloak = itemCard("Traveler's Cloak");
    expect(within(cloak).getByTestId("shop-price")).toHaveTextContent("10");
    expect(within(cloak).getByText("Common")).toBeInTheDocument();

    const crown = itemCard("Crown of Tides");
    expect(within(crown).getByTestId("shop-price")).toHaveTextContent("100");
    expect(within(crown).getByText("Legendary")).toBeInTheDocument();
    expect(within(crown).getByText(/Item rarity/)).toBeInTheDocument();
  });

  it("shows the current balance inside the drawer", () => {
    renderDrawer({ coins: 42 });

    const drawer = screen.getByRole("dialog");
    expect(within(drawer).getByTestId("coin-count")).toHaveTextContent("42");
    expect(within(drawer).getByTestId("coin-indicator")).toBeVisible();
  });

  it("disables items the player cannot afford", () => {
    renderDrawer({ coins: 15 });

    const crown = itemCard("Crown of Tides");
    expect(within(crown).getByRole("button", { name: /buy/i })).toBeDisabled();
    expect(crown).toHaveAttribute("data-affordable", "false");
    expect(within(crown).getByText(/not enough coins/i)).toBeInTheDocument();

    const cloak = itemCard("Traveler's Cloak");
    expect(within(cloak).getByRole("button", { name: "Buy" })).toBeEnabled();
    expect(cloak).toHaveAttribute("data-affordable", "true");
  });

  it("marks an owned unique item as owned instead of buyable", () => {
    renderDrawer({
      items: CATALOG.map((item) =>
        item.id === "crown-of-tides" ? { ...item, owned: true } : item,
      ),
      coins: 200,
    });

    const crown = itemCard("Crown of Tides");
    expect(crown).toHaveAttribute("data-owned", "true");
    expect(within(crown).getByRole("button", { name: "Owned" })).toBeDisabled();
    expect(within(crown).queryByRole("button", { name: "Buy" })).not.toBeInTheDocument();
  });

  it("disables purchases once the adventure is complete", () => {
    renderDrawer({ coins: 200, disabled: true });

    const cloak = itemCard("Traveler's Cloak");
    const buy = within(cloak).getByRole("button", {
      name: /Buy.*adventure complete/i,
    });
    expect(buy).toBeDisabled();
    expect(buy).toHaveAttribute("title", "The adventure is complete");
  });

  it("asks for confirmation and can be cancelled", () => {
    const { onPurchase } = renderDrawer();

    const cloak = itemCard("Traveler's Cloak");
    fireEvent.click(within(cloak).getByRole("button", { name: "Buy" }));

    expect(within(cloak).getByText("Buy Traveler's Cloak for 10 coins?")).toBeVisible();

    fireEvent.click(within(cloak).getByRole("button", { name: "Cancel" }));

    expect(within(cloak).queryByRole("button", { name: "Confirm" })).not.toBeInTheDocument();
    expect(onPurchase).not.toHaveBeenCalled();
  });

  it("buys the confirmed item and reports success", async () => {
    const { onPurchase } = renderDrawer();

    const cloak = itemCard("Traveler's Cloak");
    fireEvent.click(within(cloak).getByRole("button", { name: "Buy" }));
    fireEvent.click(within(cloak).getByRole("button", { name: "Confirm" }));

    expect(onPurchase).toHaveBeenCalledTimes(1);
    expect(onPurchase).toHaveBeenCalledWith("travelers-cloak");
    expect(await screen.findByTestId("shop-message")).toHaveTextContent(
      "Traveler's Cloak was added to your inventory.",
    );
  });

  it("reports a rejected purchase without claiming success", async () => {
    const onPurchase = vi.fn().mockResolvedValue(false);
    renderDrawer({ onPurchase });

    const cloak = itemCard("Traveler's Cloak");
    fireEvent.click(within(cloak).getByRole("button", { name: "Buy" }));
    fireEvent.click(within(cloak).getByRole("button", { name: "Confirm" }));

    const message = await screen.findByRole("alert");
    expect(message).toHaveTextContent("Traveler's Cloak could not be bought.");
  });

  it("cannot double-buy while the first purchase is in flight", async () => {
    const pending = deferred<boolean>();
    const onPurchase = vi.fn().mockReturnValue(pending.promise);
    renderDrawer({ onPurchase });

    const cloak = itemCard("Traveler's Cloak");
    fireEvent.click(within(cloak).getByRole("button", { name: "Buy" }));
    const confirm = within(cloak).getByRole("button", { name: "Confirm" });

    fireEvent.click(confirm);
    fireEvent.click(confirm);

    expect(onPurchase).toHaveBeenCalledTimes(1);

    pending.resolve(true);
    expect(await screen.findByTestId("shop-message")).toHaveTextContent(/added to your inventory/);
    expect(onPurchase).toHaveBeenCalledTimes(1);
  });

  it("closes with the close button", () => {
    renderDrawer();

    fireEvent.click(screen.getByRole("button", { name: "Close shop" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByTestId("shop-trigger")).toHaveFocus();
  });

  it("closes on Escape", () => {
    renderDrawer();

    fireEvent.keyDown(document, { key: "Escape" });

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByTestId("shop-trigger")).toHaveFocus();
  });

  it("keeps Tab focus inside the open drawer", () => {
    renderDrawer();
    const drawer = screen.getByRole("dialog");
    const close = screen.getByRole("button", { name: "Close shop" });
    close.focus();

    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });

    expect(drawer.contains(document.activeElement)).toBe(true);
    expect(close).not.toHaveFocus();
  });

  it("explains an empty catalog", () => {
    renderDrawer({ items: [] });

    expect(screen.getByText("The shop has nothing in stock.")).toBeVisible();
  });
});
