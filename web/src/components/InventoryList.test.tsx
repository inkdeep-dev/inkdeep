import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { InventoryList } from "./InventoryList";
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

describe("InventoryList", () => {
  it("lists owned items with descriptions and rarity styling", () => {
    render(<InventoryList items={ITEMS} />);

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
    render(<InventoryList items={[]} />);

    expect(
      screen.getByText("You are carrying nothing yet."),
    ).toBeInTheDocument();
  });

  it("renders nothing collapsible, so the hero sheet owns the toggle", () => {
    const { container } = render(<InventoryList items={ITEMS} />);

    expect(container.querySelector("details")).toBeNull();
    expect(container.querySelector("summary")).toBeNull();
  });
});
