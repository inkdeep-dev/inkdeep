import { afterEach, describe, expect, it, vi } from "vitest";

import { gameApi } from "./api";

function failure(headers: Record<string, string>) {
  return {
    ok: false,
    status: 429,
    headers: {
      get: (name: string) =>
        Object.entries(headers).find(
          ([key]) => key.toLowerCase() === name.toLowerCase()
        )?.[1] ?? null,
    },
    json: async () => ({ detail: "The daily model-call budget has been exhausted." }),
  } as Response;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("gameApi rate limit headers", () => {
  it("exposes the limiter scope alongside Retry-After", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        failure({ "Retry-After": "36000", "X-Rate-Limit-Scope": "Daily-IP" })
      )
    );

    await expect(gameApi.getBudget()).rejects.toMatchObject({
      name: "ApiError",
      status: 429,
      retryAfter: 36_000,
      rateLimitScope: "daily-ip",
    });
  });

  it("leaves the scope null when the API does not send one", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(failure({ "Retry-After": "7" }))
    );

    await expect(gameApi.getBudget()).rejects.toMatchObject({
      status: 429,
      retryAfter: 7,
      rateLimitScope: null,
    });
  });
});
