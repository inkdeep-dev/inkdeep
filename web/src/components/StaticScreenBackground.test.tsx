import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { StaticScreenBackground } from "./StaticScreenBackground";
import {
  staticScreenArt,
  type StaticScreen,
} from "../utils/staticScreenArt";

vi.mock("./SceneBackground", () => ({
  SceneBackground: ({
    imageUrl,
    imageAlt,
    mode,
  }: {
    imageUrl?: string | null;
    imageAlt?: string | null;
    mode: string;
  }) => (
    <div
      data-testid="scene-background"
      data-url={imageUrl ?? ""}
      data-alt={imageAlt ?? ""}
      data-mode={mode}
    />
  ),
}));

const MODES = ["fantasy", "fun"] as const;
const SCREENS: StaticScreen[] = [
  "landing",
  "setup",
  "loading",
  "character",
  "defeat",
  "epilogue",
];

describe("staticScreenArt", () => {
  it("gives every fixed screen mode-appropriate committed art", () => {
    for (const screen of SCREENS) {
      for (const mode of MODES) {
        const art = staticScreenArt(screen, mode);
        expect(art, `${screen}/${mode}`).not.toBeNull();
        expect(art?.url, `${screen}/${mode}`).toMatch(/^\/images\/static\//);
        expect(art?.alt, `${screen}/${mode}`).not.toBe("");
      }
    }
  });

  it("never crosses fantasy and fun art", () => {
    for (const screen of ["setup", "loading", "character", "defeat", "epilogue"] as const) {
      const fantasy = staticScreenArt(screen, "fantasy");
      const fun = staticScreenArt(screen, "fun");

      expect(fantasy?.url).not.toBe(fun?.url);
      expect(fantasy?.url).not.toContain("fun");
      expect(fun?.url).not.toContain("fantasy");
    }
  });

  it("reuses the hero-choice art while characters are generated", () => {
    expect(staticScreenArt("loading", "fantasy")).toEqual(
      staticScreenArt("character", "fantasy"),
    );
    expect(staticScreenArt("loading", "fun")).toEqual(
      staticScreenArt("character", "fun"),
    );
  });

  it("keeps the landing screen in its fantasy frame", () => {
    expect(staticScreenArt("landing", "fun")).toEqual(
      staticScreenArt("landing", "fantasy"),
    );
  });
});

describe("StaticScreenBackground", () => {
  it("passes the mode and art through to the scene layer", () => {
    render(<StaticScreenBackground screen="setup" mode="fun" />);

    const background = screen.getByTestId("scene-background");
    expect(background).toHaveAttribute(
      "data-url",
      staticScreenArt("setup", "fun")?.url,
    );
    expect(background).toHaveAttribute("data-mode", "fun");
  });

  it("renders the landing art with the fantasy scrim in every mode", () => {
    render(<StaticScreenBackground screen="landing" mode="fun" />);

    const background = screen.getByTestId("scene-background");
    expect(background).toHaveAttribute(
      "data-url",
      staticScreenArt("landing", "fantasy")?.url,
    );
    expect(background).toHaveAttribute("data-mode", "fantasy");
  });
});
