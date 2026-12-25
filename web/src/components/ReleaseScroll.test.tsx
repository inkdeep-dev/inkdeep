import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ReleaseScroll, type ReleaseEntry } from './ReleaseScroll';
import { gameTheme } from '../theme/gameTheme';

const theme = gameTheme('fantasy');

const RELEASES: ReleaseEntry[] = [
  {
    tag: 'v0.4.2',
    date: '2026-12-20',
    url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.2',
    highlights: 'The dungeon remembers your last run.',
    sections: [
      { title: 'New', items: ['Show the release version on the landing screen'] },
      { title: 'Fixes', items: ['Reject stale option sets'] },
    ],
  },
  {
    tag: 'v0.4.1',
    date: '2026-12-10',
    url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.1',
    highlights: null,
    sections: [],
  },
];

describe('ReleaseScroll', () => {
  it('renders nothing when there is no changelog data', () => {
    const { container } = render(<ReleaseScroll releases={[]} theme={theme} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('opens inline, lists releases newest first, and closes with Escape', () => {
    render(<ReleaseScroll releases={RELEASES} theme={theme} />);
    const toggle = screen.getByRole('button', { name: 'Release chronicle' });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    const panel = screen.getByRole('region', { name: 'Release chronicle' });
    const tags = within(panel)
      .getAllByRole('heading', { level: 2 })
      .map((heading) => heading.textContent);
    expect(tags).toEqual(['v0.4.2', 'v0.4.1']);
    expect(within(panel).getByText('The dungeon remembers your last run.')).toBeVisible();
    expect(within(panel).getByText('Show the release version on the landing screen')).toBeVisible();
    expect(within(panel).getByText('No player-facing changes listed.')).toBeVisible();

    const date = within(panel).getByText('Dec 20, 2026');
    expect(date).toHaveAttribute('datetime', '2026-12-20');
    const link = within(panel).getByRole('link', { name: 'Release v0.4.2' });
    expect(link).toHaveAttribute('href', RELEASES[0].url);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('region', { name: 'Release chronicle' })).not.toBeInTheDocument();
    expect(toggle).toHaveFocus();
  });

  it('renders notes as plain text', () => {
    render(
      <ReleaseScroll
        releases={[
          {
            ...RELEASES[0],
            sections: [{ title: 'Changes', items: ['<script>alert(1)</script>'] }],
          },
        ]}
        theme={theme}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Release chronicle' }));
    expect(screen.getByText('<script>alert(1)</script>')).toBeVisible();
    expect(document.querySelector('script')).toBeNull();
  });
});
