import React, { useCallback, useEffect, useId, useRef, useState } from 'react';

import type { GameTheme } from '../theme/gameTheme';

export interface ReleaseSection {
  title: string;
  items: string[];
}

export interface ReleaseEntry {
  tag: string;
  date: string;
  url: string;
  highlights: string | null;
  sections: ReleaseSection[];
}

interface ReleaseScrollProps {
  releases: ReleaseEntry[];
  theme: GameTheme;
}

const DATE_FORMAT = new Intl.DateTimeFormat('en-US', {
  year: 'numeric',
  month: 'short',
  day: 'numeric',
  timeZone: 'UTC',
});

const formatReleaseDate = (date: string): string => {
  const parsed = new Date(`${date}T00:00:00Z`);
  return Number.isNaN(parsed.getTime()) ? date : DATE_FORMAT.format(parsed);
};

/**
 * The landing screen's release chronicle: a quiet toggle beside the version
 * colophon that unrolls a plain-text changelog inline.
 */
export const ReleaseScroll: React.FC<ReleaseScrollProps> = ({ releases, theme }) => {
  const [open, setOpen] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  const close = useCallback(() => {
    setOpen(false);
    toggleRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') close();
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [open, close]);

  if (releases.length === 0) return null;

  return (
    <div className="contents">
      <button
        ref={toggleRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        aria-label="Release chronicle"
        onClick={() => (open ? close() : setOpen(true))}
        className={`rounded-sm text-[11px] uppercase tracking-[0.18em] ${theme.link}`}
      >
        Read the chronicle
      </button>

      {open && (
        <section
          id={panelId}
          aria-label="Release chronicle"
          className={`basis-full w-full rounded-sm p-4 text-left transition-[opacity,transform] duration-200 ease-out motion-reduce:transition-none sm:p-5 ${theme.panel}`}
        >
          <span aria-hidden="true" className={`mx-auto mb-3 block h-px w-full ${theme.rule} opacity-50`} />
          <div className="max-h-80 space-y-6 overflow-y-auto pr-1">
            {releases.map((release) => (
              <article key={release.tag} className="min-w-0 space-y-2.5">
                <header className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <h2 className={`text-xl font-medium tracking-tight ${theme.display} ${theme.text}`}>
                    {release.tag}
                  </h2>
                  <div className="flex items-center gap-3">
                    {release.date && (
                      <time
                        dateTime={release.date}
                        className={`text-[11px] uppercase tracking-[0.16em] ${theme.muted}`}
                      >
                        {formatReleaseDate(release.date)}
                      </time>
                    )}
                    {release.url && (
                      <a
                        href={release.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        aria-label={`Release ${release.tag}`}
                        className={`rounded-sm text-[11px] ${theme.link}`}
                      >
                        Release notes
                      </a>
                    )}
                  </div>
                </header>

                {release.highlights && (
                  <p className={`break-words text-sm leading-relaxed ${theme.display} ${theme.text}`}>
                    {release.highlights}
                  </p>
                )}

                {release.sections.map((section) => (
                  <section key={section.title} className="space-y-1">
                    <h3 className={`text-[10px] font-medium uppercase tracking-[0.22em] ${theme.accent}`}>
                      {section.title}
                    </h3>
                    <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed">
                      {section.items.map((item, index) => (
                        <li key={`${release.tag}-${section.title}-${index}`} className={`break-words ${theme.text}`}>
                          {item}
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}

                {!release.highlights && release.sections.length === 0 && (
                  <p className={`text-sm ${theme.muted}`}>No player-facing changes listed.</p>
                )}
              </article>
            ))}
          </div>
          <span aria-hidden="true" className={`mx-auto mt-3 block h-px w-full ${theme.rule} opacity-50`} />
        </section>
      )}
    </div>
  );
};
