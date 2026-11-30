import React from 'react';
import { Github } from 'lucide-react';
import type { GameTheme } from '../theme/gameTheme';
import { resolveRepoUrl } from '../utils/repoUrl';

interface RepoLinkProps {
  /** Shared tokens for the screen the link sits on. */
  theme: GameTheme;
  /**
   * Quiet sentence shown before the link. Omit it where the bare link has to
   * share a control row with other actions.
   */
  lead?: string;
  className?: string;
}

/**
 * The project's one outbound link: source, docs, and the contribution guide.
 *
 * It is a plain anchor so a build without a repository URL simply renders
 * nothing, and forks can point it at their own copy.
 */
export const RepoLink: React.FC<RepoLinkProps> = ({ theme, lead, className = '' }) => {
  const href = resolveRepoUrl(import.meta.env.VITE_REPO_URL);
  if (!href) {
    return null;
  }

  return (
    <p className={`break-words text-xs leading-relaxed ${theme.muted} ${className}`.trim()}>
      {lead && <span>{lead} </span>}
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        aria-label="View the Inkdeep source on GitHub"
        className={`inline-flex items-center gap-1.5 rounded-sm align-baseline ${theme.link}`}
      >
        <Github aria-hidden="true" strokeWidth={1.75} className="h-3.5 w-3.5 shrink-0" />
        GitHub
      </a>
    </p>
  );
};
