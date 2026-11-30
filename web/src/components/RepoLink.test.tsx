import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { RepoLink } from './RepoLink';
import { DEFAULT_REPO_URL, resolveRepoUrl } from '../utils/repoUrl';
import { gameTheme } from '../theme/gameTheme';

const renderLink = ({ lead, className }: { lead?: string; className?: string } = {}) =>
  render(<RepoLink theme={gameTheme('fantasy')} lead={lead} className={className} />);

afterEach(() => {
  vi.unstubAllEnvs();
});

describe('RepoLink', () => {
  it('defaults to the canonical repository', () => {
    expect(DEFAULT_REPO_URL).toBe('https://github.com/inkdeep-dev/inkdeep');
    expect(resolveRepoUrl(undefined)).toBe(DEFAULT_REPO_URL);
  });

  it('renders a new-tab link to the configured repository', () => {
    vi.stubEnv('VITE_REPO_URL', 'https://example.com/fork');

    renderLink();

    const link = screen.getByRole('link', { name: 'View the Inkdeep source on GitHub' });
    expect(link).toHaveAttribute('href', 'https://example.com/fork');
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(link).toHaveTextContent('GitHub');
  });

  it('shows the quiet lead sentence when one is given', () => {
    vi.stubEnv('VITE_REPO_URL', DEFAULT_REPO_URL);

    renderLink({ lead: 'Built in the open — source, docs, and contribution guide on' });

    expect(screen.getByText(/Built in the open/)).toBeInTheDocument();
  });

  it.each(['', '   '])('renders nothing for a blank repository URL (%j)', (value) => {
    vi.stubEnv('VITE_REPO_URL', value);

    const { container } = renderLink();

    expect(container).toBeEmptyDOMElement();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });
});
