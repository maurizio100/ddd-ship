import { fileURLToPath } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import { withMermaid } from 'vitepress-plugin-mermaid'
import type { DefaultTheme } from 'vitepress'

// Base path the site is served under. '/ddd-ship/' suits a GitHub Pages project
// site (https://<owner>.github.io/ddd-ship/). Set to '/' if you serve at a domain root.
const BASE = '/ddd-ship/'
// GitHub repo the "Edit this page" / social links point at. Update the owner.
const REPO_URL = 'https://github.com/maurizio100/ddd-ship'
// Content lives in the sibling ../docs; this app (VitePress root) lives in docs_website/.
const docsRoot = fileURLToPath(new URL('../../docs/', import.meta.url))

/* ------------------------------------------------------------------ *
 * README.md is each folder's page. Every docs folder is entered through
 * its README.md — the agents read it as the folder's index, and a forge
 * shows it when you browse the folder. VitePress wants index.md for a
 * folder's own URL, so README.md is served as index.md at build time
 * (docs/arc42/README.md -> /arc42/); the file is never renamed. The one
 * index.md on disk is docs/index.md, the portal's home page.
 * ------------------------------------------------------------------ */

const README_RE = /\/README\.md$/i

function rewriteReadme(id: string): string {
  return id.replace(README_RE, '/index.md')
}

/* ------------------------------------------------------------------ *
 * Sidebar generation — scans the docs tree so every new markdown file
 * shows up automatically. Group titles come from folder names (or a
 * folder's _folder.json); page titles come from each file's first H1,
 * else its front-matter title.
 * ------------------------------------------------------------------ */

function cleanTitle(raw: string): string {
  return raw
    .replace(/`/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[*_]/g, '')
    .trim()
}

function pageTitle(absFile: string): string {
  try {
    const src = fs.readFileSync(absFile, 'utf-8')
    const m = src.match(/^#\s+(.+)$/m)
    if (m) return cleanTitle(m[1])
    const t = src.match(/^---\n[\s\S]*?^title:\s*(.+)$[\s\S]*?\n---/m)
    if (t) return cleanTitle(t[1])
  } catch {
    /* fall through to filename */
  }
  return path
    .basename(absFile, '.md')
    .replace(/[-_]/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

/* A page opts into sorting after the sub-folders with `sidebarPosition: last` in its frontmatter,
 * or out of the sidebar with `sidebarPosition: hidden` (a page reached only by links). */
function sidebarPosition(absFile: string): string | undefined {
  try {
    const fm = fs.readFileSync(absFile, 'utf-8').match(/^---\n([\s\S]*?)\n---/)
    return fm?.[1].match(/^sidebarPosition:\s*(\w+)\s*$/m)?.[1]
  } catch {
    return undefined
  }
}

/* A folder can set its sidebar title and position with a `_folder.json` file:
 * { "title": "...", "order": 1, "readmeAsLink": true }. With readmeAsLink, the folder entry
 * itself opens the folder's README.md, and the other pages are listed below it. */
function dirMeta(absDir: string): { title?: string; order?: number; readmeAsLink?: boolean } {
  try {
    return JSON.parse(fs.readFileSync(path.join(absDir, '_folder.json'), 'utf-8'))
  } catch {
    return {}
  }
}

function dirTitle(absDir: string, name: string): string {
  const title = dirMeta(absDir).title
  return typeof title === 'string' && title.trim() ? title.trim() : prettyDir(name)
}

function dirOrder(absDir: string): number {
  const order = dirMeta(absDir).order
  return typeof order === 'number' ? order : Number.MAX_SAFE_INTEGER
}

function prettyDir(name: string): string {
  return name
    .replace(/[-_]/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

const collator = new Intl.Collator('en', { numeric: true, sensitivity: 'base' })

function buildItems(absDir: string, urlPrefix: string): DefaultTheme.SidebarItem[] {
  const entries = fs.readdirSync(absDir, { withFileTypes: true })
  const hasReadme = entries.some((e) => e.isFile() && e.name === 'README.md')

  const files = entries
    .filter((e) => e.isFile() && e.name.endsWith('.md') && e.name !== 'README.md')
    .map((e) => e.name)
    .sort((a, b) => collator.compare(a, b)) // natural (numeric-aware) order

  const dirs = entries
    .filter((e) => e.isDirectory() && !e.name.startsWith('.') && !e.name.startsWith('_'))
    .map((e) => e.name)
    .sort(
      (a, b) =>
        dirOrder(path.join(absDir, a)) - dirOrder(path.join(absDir, b)) || collator.compare(a, b),
    )

  const items: DefaultTheme.SidebarItem[] = []

  // A folder's README.md becomes its landing item. Without this, a section
  // holding nothing but its README yields no items, so section() drops it and
  // the nav link falls back to '/' — which is what an empty, freshly
  // scaffolded section looks like.
  if (hasReadme) {
    items.push({
      text: pageTitle(path.join(absDir, 'README.md')),
      link: urlPrefix,
    })
  }

  const pageItem = (f: string): DefaultTheme.SidebarItem => ({
    text: pageTitle(path.join(absDir, f)),
    link: urlPrefix + f.replace(/\.md$/, ''),
  })
  const position = (f: string) => sidebarPosition(path.join(absDir, f))
  const lastFiles = files.filter((f) => position(f) === 'last')

  for (const f of files) {
    if (!position(f)) items.push(pageItem(f))
  }

  for (const d of dirs) {
    const absSub = path.join(absDir, d)
    const childItems = buildItems(absSub, `${urlPrefix}${d}/`)
    const readmeLink = `${urlPrefix}${d}/`
    if (dirMeta(absSub).readmeAsLink && childItems.some((it) => it.link === readmeLink)) {
      const others = childItems.filter((it) => it.link !== readmeLink)
      items.push(
        others.length
          ? { text: dirTitle(absSub, d), link: readmeLink, collapsed: true, items: others }
          : { text: dirTitle(absSub, d), link: readmeLink },
      )
    } else if (childItems.length) {
      items.push({ text: dirTitle(absSub, d), collapsed: true, items: childItems })
    }
  }

  for (const f of lastFiles) items.push(pageItem(f))

  return items
}

function section(dir: string, heading: string): DefaultTheme.SidebarItem[] {
  const abs = path.join(docsRoot, dir)
  if (!fs.existsSync(abs)) return []
  const items = buildItems(abs, `/${dir}/`)
  if (!items.length) return []
  return [{ text: heading, items }]
}

/* First concrete page in a section — used as the nav-bar landing link. */
function firstLink(items: DefaultTheme.SidebarItem[]): string {
  for (const it of items) {
    if (it.link) return it.link
    if (it.items) {
      const nested = firstLink(it.items)
      if (nested) return nested
    }
  }
  return '/'
}

const arc42 = section('arc42', 'Architecture (arc42)')
const adr = section('adr', 'Decisions (ADR)')
const domain = section('domain', 'Domain')
const services = section('services', 'Services')

export default withMermaid({
  title: 'Hexagonship Docs',
  description: 'Pet project for trying out Hexagonal Architecture, Domain-Driven Design and the Transactional Outbox pattern with Kafka Connect/Debezium',
  // Markdown content is the sibling ../docs dir; only the site tooling lives here.
  srcDir: docsRoot,
  base: BASE,
  lang: 'en',
  cleanUrls: true,
  lastUpdated: true,
  ignoreDeadLinks: true,
  rewrites: rewriteReadme,

  // Relative links are written against the files on disk (`../services/api/README.md`),
  // which is what a forge and the docs checker resolve. With the rewrite above the
  // page lives at the folder's URL, so point those links at the folder's index.md.
  markdown: {
    config(md) {
      md.core.ruler.push('readme-links', (state) => {
        for (const block of state.tokens) {
          for (const tok of block.children ?? []) {
            if (tok.type !== 'link_open') continue
            const href = tok.attrGet('href')
            if (!href || /^[a-z]+:|^\/|^#/i.test(href)) continue
            const [file, hash] = href.split('#', 2)
            if (!/(^|\/)README\.md$/i.test(file)) continue
            tok.attrSet('href', file.replace(/README\.md$/i, 'index.md') + (hash ? `#${hash}` : ''))
          }
        }
      })
    },
  },

  // Mermaid pulls in CommonJS leaf deps (fastdom, strictdom, …). Force Vite to
  // pre-bundle the whole cluster so its ESM `import x from 'cjs-pkg'` calls get
  // a synthesized default export — otherwise dev throws
  // "does not provide an export named 'default'" and hydration halts.
  vite: {
    optimizeDeps: {
      include: ['mermaid', 'fastdom', 'strictdom'],
    },
    ssr: {
      noExternal: ['mermaid'],
    },
  },

  head: [
    ['meta', { name: 'theme-color', content: '#1b2a3a' }],
    // The app's faces (docs/services/ship-frontend/design-guidelines.md).
    ['link', { rel: 'preconnect', href: 'https://fonts.googleapis.com' }],
    ['link', { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: '' }],
    [
      'link',
      {
        rel: 'stylesheet',
        href: 'https://fonts.googleapis.com/css2?family=Pirata+One&family=IM+Fell+English:ital@0;1&family=Alegreya+Sans:wght@400;500;700&display=swap',
      },
    ],
  ],

  themeConfig: {
    siteTitle: 'Hexagonship Docs',

    nav: [
      { text: 'Architecture', link: firstLink(arc42) },
      { text: 'Decisions', link: firstLink(adr) },
      { text: 'Domain', link: firstLink(domain) },
      { text: 'Services', link: firstLink(services) },
      { text: 'Knowledge graph', link: '/knowledge-graph' },
    ],

    // One unified sidebar shown on every page: all main sections live in the
    // left area together, rather than a separate per-section sidebar that only
    // shows the active area.
    sidebar: [...arc42, ...adr, ...domain, ...services],

    search: {
      provider: 'local',
    },

    socialLinks: [
      { icon: 'github', link: REPO_URL },
    ],

    outline: { level: [2, 3], label: 'On this page' },

    editLink: {
      pattern: `${REPO_URL}/edit/main/docs/:path`,
      text: 'Edit this page on GitHub',
    },

    lastUpdatedText: 'Last updated',

    docFooter: { prev: 'Previous', next: 'Next' },

    footer: {
      message: 'Internal documentation — Hexagonship.',
      copyright: 'Hexagonship',
    },
  },

  mermaid: {
    theme: 'default',
    themeVariables: {
      primaryColor: '#FBF5E6',
      primaryBorderColor: '#8C2F1B',
      primaryTextColor: '#1B2A3A',
      lineColor: '#5A4E3C',
      fontFamily:
        'Alegreya Sans, system-ui, -apple-system, Segoe UI, Roboto, sans-serif',
    },
  },
})
