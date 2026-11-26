import { describe, expect, it } from "vitest";

import { flairTitle, flairToNextFlourish } from "./flair";

describe("flairTitle", () => {
  it.each([
    [0, "The Steady Hand"],
    [5, "The Steady Hand"],
    [6, "The Quick-Witted"],
    [11, "The Quick-Witted"],
    [12, "The Flourishing Hero"],
    [23, "The Flourishing Hero"],
    [24, "The Unbound Improviser"],
    [30, "The Unbound Improviser"],
  ])("names %i Flair %s", (flair, title) => {
    expect(flairTitle(flair)).toBe(title);
  });
});

describe("flairToNextFlourish", () => {
  it("counts down to the next charge", () => {
    expect(flairToNextFlourish(0, 12, 0, 2)).toBe(12);
    expect(flairToNextFlourish(7, 12, 0, 2)).toBe(5);
    expect(flairToNextFlourish(12, 12, 1, 2)).toBe(12);
  });

  it("stops asking once every charge is held", () => {
    expect(flairToNextFlourish(24, 12, 2, 2)).toBeNull();
  });

  it("does not promise a threshold beyond the run cap", () => {
    expect(flairToNextFlourish(29, 12, 1, 2, 30)).toBeNull();
  });

  it("returns null for a non-positive threshold", () => {
    expect(flairToNextFlourish(0, 0, 0, 2)).toBeNull();
  });
});
