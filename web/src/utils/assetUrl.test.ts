import { describe, expect, it } from 'vitest';

import { assetUrl } from './assetUrl';

describe('assetUrl', () => {
  it('leaves root-relative paths alone at the origin root', () => {
    expect(assetUrl('/images/scenes/bridge.webp', '/')).toBe('/images/scenes/bridge.webp');
  });

  it('prefixes a project-site base path', () => {
    expect(assetUrl('/images/scenes/bridge.webp', '/inkdeep/')).toBe(
      '/inkdeep/images/scenes/bridge.webp'
    );
  });

  it('passes absolute URLs and relative paths through', () => {
    expect(assetUrl('https://cdn.example/a.webp', '/inkdeep/')).toBe('https://cdn.example/a.webp');
    expect(assetUrl('images/a.webp', '/inkdeep/')).toBe('images/a.webp');
  });

  it('returns null for an absent path', () => {
    expect(assetUrl(null)).toBeNull();
    expect(assetUrl('')).toBeNull();
    expect(assetUrl(undefined)).toBeNull();
  });
});
