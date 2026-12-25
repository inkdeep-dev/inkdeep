import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const OMITTED_TYPES = new Set([
  "chore",
  "docs",
  "test",
  "refactor",
  "ci",
  "build",
  "style",
  "deps",
]);

const TYPE_SECTIONS = {
  feat: "New",
  fix: "Fixes",
  perf: "Fixes",
  revert: "Fixes",
};

const SECTION_ORDER = ["New", "Fixes", "Changes"];
const HIGHLIGHTS_RE =
  /<!--\s*inkdeep:highlights\s*-->([\s\S]*?)<!--\s*\/inkdeep:highlights\s*-->/i;
const BULLET_RE = /^\s*[-*]\s+(.*)$/;
const AUTHOR_SUFFIX_RE =
  /\s+by\s+@[\w-]+(?:\[bot\])?\s+in\s+https?:\/\/\S+\s*$/i;
const AUTHOR_ONLY_RE = /\s+by\s+@[\w-]+(?:\[bot\])?\s*$/i;
const DEPENDABOT_RE = /\bby\s+@dependabot(?:\[bot\])?\b/i;
const DEPENDABOT_PREFIX_RE = /^(?:chore|build)\(deps/i;
const COMMIT_PREFIX_RE = /^([a-z]+)(?:\([^)]*\))?!?:\s+(.*)$/i;

function plainText(value) {
  return value.replace(/\s+/g, " ").trim();
}

function stripHtmlComments(value) {
  let result = "";
  let index = 0;
  while (index < value.length) {
    const start = value.indexOf("<!--", index);
    if (start === -1) {
      result += value.slice(index);
      break;
    }
    result += value.slice(index, start);
    const end = value.indexOf("-->", start + 4);
    if (end === -1) break;
    index = end + 3;
  }
  return result;
}

export function parseReleaseNotes(body) {
  let source = typeof body === "string" ? body : "";
  let highlights = null;
  const highlightMatch = source.match(HIGHLIGHTS_RE);
  if (highlightMatch) {
    highlights = plainText(highlightMatch[1]) || null;
    source = source.replace(HIGHLIGHTS_RE, "");
  }

  const groups = new Map();
  for (const rawLine of stripHtmlComments(source).split(/\r?\n/)) {
    const match = rawLine.match(BULLET_RE);
    if (!match) continue;
    const line = match[1].trim();
    if (!line || DEPENDABOT_RE.test(line) || DEPENDABOT_PREFIX_RE.test(line)) {
      continue;
    }

    let section = "Changes";
    let text = line;
    const prefix = line.match(COMMIT_PREFIX_RE);
    if (prefix) {
      const type = prefix[1].toLowerCase();
      if (OMITTED_TYPES.has(type)) continue;
      section = TYPE_SECTIONS[type] ?? "Changes";
      text = prefix[2].trim();
    }
    text = text.replace(AUTHOR_SUFFIX_RE, "").replace(AUTHOR_ONLY_RE, "").trim();
    if (!text) continue;

    const items = groups.get(section) ?? [];
    items.push(text);
    groups.set(section, items);
  }

  const sections = SECTION_ORDER.filter((title) => groups.has(title)).map(
    (title) => ({ title, items: groups.get(title) }),
  );
  return { highlights, sections };
}

export function parseReleases(payload) {
  if (!Array.isArray(payload)) return [];
  return payload
    .filter(
      (release) =>
        release &&
        typeof release === "object" &&
        !release.draft &&
        typeof release.tag_name === "string" &&
        /^v0\./.test(release.tag_name),
    )
    .map((release) => {
      const notes = parseReleaseNotes(release.body);
      return {
        tag: release.tag_name.trim(),
        date: String(release.published_at || release.created_at || "").slice(0, 10),
        url: typeof release.html_url === "string" ? release.html_url : "",
        highlights: notes.highlights,
        sections: notes.sections,
      };
    })
    .sort((left, right) => {
      const byDate = right.date.localeCompare(left.date);
      return byDate !== 0 ? byDate : right.tag.localeCompare(left.tag);
    });
}

export function serializeReleases(releases) {
  return `${JSON.stringify(releases, null, 2)}\n`;
}

const DEFAULT_API_URL =
  "https://api.github.com/repos/inkdeep-dev/inkdeep/releases?per_page=100";
const OUTPUT_PATH = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../src/generated/releases.json",
);

export async function run() {
  let releases = [];
  try {
    const headers = {
      Accept: "application/vnd.github+json",
      "User-Agent": "Inkdeep-release-chronicle",
    };
    if (process.env.GITHUB_TOKEN) {
      headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
    }
    const response = await fetch(process.env.INK_DEEP_RELEASES_URL || DEFAULT_API_URL, {
      headers,
    });
    if (!response.ok) {
      throw new Error(`GitHub responded with status ${response.status}`);
    }
    releases = parseReleases(await response.json());
  } catch (error) {
    console.warn(
      `Release chronicle unavailable (${error instanceof Error ? error.message : "fetch failed"}). Building without it.`,
    );
  }
  mkdirSync(dirname(OUTPUT_PATH), { recursive: true });
  writeFileSync(OUTPUT_PATH, serializeReleases(releases));
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  await run();
}
