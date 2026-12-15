/// <reference types="vite/client" />

interface ImportMetaEnv {
  /**
   * Release tag baked in at build time, for example `v0.4.1`. The landing
   * colophon only renders when this is set, so local and manual builds stay
   * unversioned.
   */
  readonly VITE_APP_VERSION?: string;
  /**
   * Public repository URL for the GitHub backlink. Build-time only; an empty
   * value hides the link so a fork can opt out.
   */
  readonly VITE_REPO_URL?: string;
}
