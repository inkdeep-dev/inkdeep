import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SceneBackground } from "./SceneBackground";

interface FakeImage {
  src: string;
  decoding: string;
  onload: (() => void) | null;
  onerror: (() => void) | null;
}

let created: FakeImage[] = [];

class FakeImageConstructor implements FakeImage {
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  decoding = "";
  #src = "";

  get src() {
    return this.#src;
  }

  set src(value: string) {
    this.#src = value;
    created.push(this);
  }
}

describe("SceneBackground", () => {
  beforeEach(() => {
    created = [];
    vi.useFakeTimers();
    vi.stubGlobal("Image", FakeImageConstructor);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("renders nothing when no scene matched, leaving the gradient visible", () => {
    render(<SceneBackground imageUrl={null} imageAlt={null} mode="fantasy" />);

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });

  it("shows the scene only after it has loaded", () => {
    render(
      <SceneBackground
        imageUrl="/images/scenes/bridge.webp"
        imageAlt="A rusted bridge"
        mode="fantasy"
      />,
    );

    expect(screen.queryByRole("img")).not.toBeInTheDocument();

    act(() => created[0].onload?.());

    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      "/images/scenes/bridge.webp",
    );
    expect(screen.getByRole("img")).toHaveAccessibleName("A rusted bridge");
  });

  it("fills a positioned parent when rendered inline", () => {
    render(
      <SceneBackground
        imageUrl="/images/scenes/bridge.webp"
        imageAlt="A rusted bridge"
        mode="fantasy"
        variant="inline"
        className="lg:hidden"
      />,
    );

    act(() => created[0].onload?.());

    const layer = document.querySelector('[data-variant="inline"]');
    expect(layer).toHaveClass("absolute", "inset-0", "lg:hidden");
    expect(layer).not.toHaveClass("fixed");
    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      "/images/scenes/bridge.webp",
    );
    expect(screen.getByRole("img")).toHaveAccessibleName("A rusted bridge");
  });

  it("keeps the gradient when the image fails to load", () => {
    const { rerender } = render(
      <SceneBackground imageUrl="/images/scenes/missing.webp" mode="fantasy" />,
    );

    act(() => created[0].onerror?.());

    expect(screen.queryByRole("img")).not.toBeInTheDocument();

    // A known failure is not retried on every render.
    rerender(
      <SceneBackground imageUrl="/images/scenes/missing.webp" mode="fantasy" />,
    );
    expect(created).toHaveLength(1);
  });

  it("cross-fades to the next scene and then drops the old layer", () => {
    const { rerender } = render(
      <SceneBackground
        imageUrl="/images/scenes/a.webp"
        imageAlt="Scene A"
        mode="fantasy"
      />,
    );
    act(() => created[0].onload?.());

    rerender(
      <SceneBackground
        imageUrl="/images/scenes/b.webp"
        imageAlt="Scene B"
        mode="fantasy"
      />,
    );
    act(() => created[1].onload?.());

    // The outgoing layer stays visible but is hidden from assistive tech.
    expect(screen.getByRole("img")).toHaveAttribute(
      "src",
      "/images/scenes/b.webp",
    );
    expect(screen.getByRole("img")).toHaveAccessibleName("Scene B");
    expect(
      document.querySelector('img[src="/images/scenes/a.webp"]'),
    ).not.toBeNull();

    act(() => vi.advanceTimersByTime(1000));

    expect(
      document.querySelector('img[src="/images/scenes/a.webp"]'),
    ).toBeNull();
    expect(screen.getByAltText("Scene B")).toBeInTheDocument();
  });

  it("clears the scene when the next encounter has no match", () => {
    const { rerender } = render(
      <SceneBackground
        imageUrl="/images/scenes/a.webp"
        imageAlt="Scene A"
        mode="fantasy"
      />,
    );
    act(() => created[0].onload?.());

    rerender(<SceneBackground imageUrl={null} imageAlt={null} mode="fantasy" />);
    expect(
      document.querySelector('img[src="/images/scenes/a.webp"]'),
    ).not.toBeNull();

    act(() => vi.advanceTimersByTime(1000));
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});
