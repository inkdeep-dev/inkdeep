import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { InventoryPanel } from "./InventoryPanel";
import type { Item } from "../types/game";

const ITEMS: Item[] = [
  {
    id: "item-1",
    name: "Rusted Key",
    description: "Cold iron, still warm from the lock it failed to open.",
    rarity: "rare",
    kind: "tool",
  },
  {
    id: "item-2",
    name: "Sun Charm",
    description: "",
    rarity: "epic",
    kind: "scroll",
  },
];

describe("InventoryPanel", () => {
  it("starts collapsed and counts the carried items", () => {
    const { container } = render(<InventoryPanel items={ITEMS} />);

    const details = container.querySelector("details");
    expect(details).not.toBeNull();
    expect(details).not.toHaveAttribute("open");
    expect(screen.getByText("Inventory (2)")).toBeInTheDocument();
  });

  it("lists owned items with descriptions and rarity styling", () => {
    render(<InventoryPanel items={ITEMS} />);

    expect(screen.getByText("Rusted Key")).toBeInTheDocument();
    expect(
      screen.getByText("Cold iron, still warm from the lock it failed to open."),
    ).toBeInTheDocument();
    expect(document.querySelector('[data-rarity="rare"]')).toHaveTextContent(
      "Rare",
    );
    expect(screen.getByText("Sun Charm")).toBeInTheDocument();
    expect(document.querySelector('[data-rarity="epic"]')).toHaveTextContent(
      "Epic",
    );
  });

  it("shows a clear empty state", () => {
    render(<InventoryPanel items={[]} />);

    expect(screen.getByText("Inventory (0)")).toBeInTheDocument();
    expect(
      screen.getByText("You are carrying nothing yet."),
    ).toBeInTheDocument();
  });

  it("expands when the summary is activated", () => {
    const { container } = render(<InventoryPanel items={ITEMS} />);
    const details = container.querySelector("details") as HTMLDetailsElement;

    fireEvent.click(screen.getByText("Inventory (2)"));

    expect(details.open).toBe(true);
  });
});
