import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { HealthIndicator } from "./HealthIndicator";

describe("HealthIndicator", () => {
  it("shows the remaining and maximum health as text", () => {
    render(<HealthIndicator health={4} maxHealth={6} />);

    expect(screen.getByTestId("health-value")).toHaveTextContent("4");
    expect(screen.getByTestId("health-max")).toHaveTextContent("6");
  });

  it("exposes health through an accessible label, not colour alone", () => {
    render(<HealthIndicator health={2} maxHealth={9} />);

    expect(screen.getByRole("img", { name: "Health 2 of 9" })).toBeVisible();
  });

  it("treats missing values as zero", () => {
    render(<HealthIndicator />);

    expect(screen.getByTestId("health-value")).toHaveTextContent("0");
    expect(screen.getByTestId("health-max")).toHaveTextContent("0");
    expect(screen.getByRole("img", { name: "Health 0 of 0" })).toBeVisible();
  });

  it("explains the health lost on the last failure", () => {
    render(<HealthIndicator health={4} maxHealth={6} lastDamage={2} />);

    expect(
      screen.getByRole("img", {
        name: "Health 4 of 6. Lost 2 health on the last failure.",
      }),
    ).toBeVisible();
  });
});
