/** Canonical repository; a fork can repoint it with `VITE_REPO_URL`. */
export const DEFAULT_REPO_URL = 'https://github.com/inkdeep-dev/inkdeep';

/** An empty or blank `VITE_REPO_URL` is the opt-out, so the link disappears. */
export const resolveRepoUrl = (configured: string | undefined): string =>
  (configured ?? DEFAULT_REPO_URL).trim();
