import { describe, expect, it } from 'vitest';

import {
  parseReleaseNotes,
  parseReleases,
  serializeReleases,
} from '../../scripts/fetch-releases.mjs';

const RELEASES = [
  {
    tag_name: 'v0.4.2',
    published_at: '2026-12-20T12:00:00Z',
    html_url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.2',
    body: [
      '<!-- inkdeep:highlights -->',
      '  A short player-facing blurb.  ',
      '<!-- /inkdeep:highlights -->',
      '## What\'s Changed',
      '* feat(web): show the release version by @inkdeep-agent in https://github.com/inkdeep-dev/inkdeep/pull/1',
      '* fix(api): reject stale option sets by @inkdeep-agent in https://github.com/inkdeep-dev/inkdeep/pull/2',
      '* chore(deps): bump vite by @dependabot[bot] in https://github.com/inkdeep-dev/inkdeep/pull/3',
      '* docs: update guide by @inkdeep-agent in https://github.com/inkdeep-dev/inkdeep/pull/4',
      '* Bump package by @dependabot[bot] in https://github.com/inkdeep-dev/inkdeep/pull/5',
      '* Plain change without a prefix by @someone in https://github.com/inkdeep-dev/inkdeep/pull/6',
      '<!-- internal comment -->',
      '**Full Changelog**: https://github.com/inkdeep-dev/inkdeep/compare/v0.4.1...v0.4.2',
    ].join('\n'),
  },
  {
    tag_name: 'v0.4.1',
    published_at: '2026-12-10T10:00:00Z',
    html_url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.1',
    body: '',
  },
  {
    tag_name: 'v0.4.0',
    published_at: '2026-12-01T10:00:00Z',
    html_url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.0',
    body: '* chore: housekeeping by @inkdeep-agent in https://github.com/inkdeep-dev/inkdeep/pull/9',
  },
  {
    tag_name: 'v1.0.0',
    published_at: '2027-01-01T10:00:00Z',
    html_url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v1.0.0',
    body: '* feat: future release',
  },
  {
    tag_name: 'v0.3.0',
    draft: true,
    published_at: '2026-11-01T10:00:00Z',
    body: '* feat: draft',
  },
];

describe('release chronicle generator', () => {
  it('filters, cleans, groups, and sorts releases deterministically', () => {
    const parsed = parseReleases(RELEASES);

    expect(parsed.map((release) => release.tag)).toEqual([
      'v0.4.2',
      'v0.4.1',
      'v0.4.0',
    ]);
    expect(parsed[0]).toEqual({
      tag: 'v0.4.2',
      date: '2026-12-20',
      url: 'https://github.com/inkdeep-dev/inkdeep/releases/tag/v0.4.2',
      highlights: 'A short player-facing blurb.',
      sections: [
        {
          title: 'New',
          items: ['show the release version'],
        },
        {
          title: 'Fixes',
          items: ['reject stale option sets'],
        },
        {
          title: 'Changes',
          items: ['Plain change without a prefix'],
        },
      ],
    });
    expect(parsed[1].sections).toEqual([]);
    expect(parsed[1].highlights).toBeNull();
    expect(parsed[2].sections).toEqual([]);
    expect(serializeReleases(parsed)).toBe(serializeReleases(parseReleases(RELEASES)));
  });

  it('drops dependabot, dependency prefixes, omitted types, comments, and full changelog', () => {
    const notes = parseReleaseNotes(RELEASES[0].body);

    expect(notes.highlights).toBe('A short player-facing blurb.');
    expect(JSON.stringify(notes)).not.toContain('dependabot');
    expect(JSON.stringify(notes)).not.toContain('chore');
    expect(JSON.stringify(notes)).not.toContain('Full Changelog');
    expect(JSON.stringify(notes)).not.toContain('internal comment');
  });

  it('handles missing highlights and non-array payloads', () => {
    expect(parseReleaseNotes('* fix: tidy').highlights).toBeNull();
    expect(parseReleases(null)).toEqual([]);
    expect(parseReleases({})).toEqual([]);
  });
});
