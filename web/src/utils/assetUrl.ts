/**
 * Resolve a root-relative asset path against the deployed base path.
 *
 * Public images are written as `/images/...` by both the static screen art and
 * the API's encounter payloads. A GitHub Pages project site is served from
 * `/<repository>/`, so those paths need Vite's base prefixed. Absolute URLs and
 * already-relative paths are returned unchanged.
 */
export function assetUrl(
  path: string | null | undefined,
  base: string = import.meta.env.BASE_URL
): string | null {
  if (!path) return null;
  if (!path.startsWith('/')) return path;
  return `${base.replace(/\/$/, '')}${path}`;
}
