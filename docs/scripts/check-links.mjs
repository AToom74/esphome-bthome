// Check that every internal link and image in the built site resolves to a
// file in dist/. Run after `astro build`: `bun run check-links`.
//
// Internal means same-site: root-relative (`/esphome-bthome/...`) or relative
// links. External URLs are not fetched. In-page anchors (`#id`) are checked
// against the ids on the target page.

import { readFileSync, readdirSync, statSync, existsSync } from 'node:fs';
import { join, dirname, relative, resolve, posix } from 'node:path';

const DIST = resolve(process.argv[2] ?? 'dist');
const BASE = '/esphome-bthome';

const htmlFiles = [];
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (name.endsWith('.html')) htmlFiles.push(p);
  }
};
walk(DIST);

const idsCache = new Map();
const idsOf = (file) => {
  if (!idsCache.has(file)) {
    const html = readFileSync(file, 'utf8');
    idsCache.set(file, new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1])));
  }
  return idsCache.get(file);
};

// Map a URL path (already without the base) to the file that serves it.
const target = (urlPath) => {
  const p = join(DIST, decodeURIComponent(urlPath));
  if (existsSync(p) && statSync(p).isFile()) return p;
  const index = join(p, 'index.html');
  if (existsSync(index)) return index;
  return null;
};

const problems = [];
for (const file of htmlFiles) {
  const html = readFileSync(file, 'utf8');
  // Only check the page content, not Starlight's own chrome (sidebar, header).
  const main = html.match(/<main[\s\S]*<\/main>/)?.[0] ?? '';
  const pageUrl = `/${relative(DIST, dirname(file)).split('\\').join('/')}/`.replace(/\/+$/, '/');

  for (const [, attr, url] of main.matchAll(/\s(href|src)="([^"]*)"/g)) {
    if (!url || /^[a-z][a-z0-9+.-]*:/i.test(url) || url.startsWith('//')) continue; // external, mailto:, data:
    const [pathPart, hash] = url.split('#');
    const withoutQuery = pathPart.split('?')[0];

    let urlPath;
    if (withoutQuery === '') {
      urlPath = pageUrl;
    } else if (withoutQuery.startsWith('/')) {
      if (!withoutQuery.startsWith(`${BASE}/`) && withoutQuery !== BASE) {
        problems.push(`${relative(DIST, file)}: ${attr}="${url}" is missing the ${BASE} base path`);
        continue;
      }
      urlPath = withoutQuery.slice(BASE.length) || '/';
    } else {
      urlPath = posix.join(pageUrl, withoutQuery);
    }

    const dest = target(urlPath);
    if (!dest) {
      problems.push(`${relative(DIST, file)}: ${attr}="${url}" does not exist`);
    } else if (hash && dest.endsWith('.html') && !idsOf(dest).has(hash)) {
      problems.push(`${relative(DIST, file)}: ${attr}="${url}" has no #${hash} anchor`);
    }
  }
}

if (problems.length) {
  console.error(`${problems.length} broken link(s):`);
  for (const p of problems) console.error(`  ${p}`);
  process.exit(1);
}
console.log(`Checked ${htmlFiles.length} pages: all internal links resolve.`);
