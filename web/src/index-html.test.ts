import { describe, expect, it } from "vitest";
import html from "../index.html?raw";

describe("production page metadata", () => {
  it("ships no template branding or third-party runtime scripts", () => {
    expect(html).not.toMatch(/lovable|gpteng/i);
    expect(html).not.toMatch(/<script[^>]+src=["']https?:\/\//i);
  });

  it("keeps absolute social metadata behind the build-time site origin", () => {
    expect(html).toContain('<link rel="canonical" href="%SITE_URL%/" />');
    expect(html).toContain('<meta property="og:image" content="%SITE_URL%/og-image.png" />');
    expect(html).toContain('<meta name="twitter:image" content="%SITE_URL%/og-image.png" />');
  });

  it("publishes structured data with an absolute site URL", () => {
    expect(html).toContain('"@type": "WebApplication"');
    expect(html).toContain('"url": "%SITE_URL%/"');
    expect(html).toContain('"applicationCategory": "GameApplication"');
  });
});
