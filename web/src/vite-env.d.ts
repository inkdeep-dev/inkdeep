/// <reference types="vite/client" />

interface ImportMetaEnv {
  /**
   * Public repository URL for the GitHub backlink. Build-time only; an empty
   * value hides the link so a fork can opt out.
   */
  readonly VITE_REPO_URL?: string;
}
