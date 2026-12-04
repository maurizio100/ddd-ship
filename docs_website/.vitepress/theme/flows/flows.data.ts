import fs from 'node:fs'
import path from 'node:path'
import { defineLoader } from 'vitepress'
import { decisionBullets, docStatements, links, plain } from './markdown.ts'
import { mergeRules, type QuotedRule } from './rules.ts'
import type { Flow } from './types.ts'

// Reads every flow at build time and resolves each quote to the full statement it comes from, so the
// viewer shows the rule without the flow copying it. Domain flows are docs/domain/flows/*.json, quoting
// the context files; integration flows (*.flow.json) are the ones docs/domain/flows/README.md links,
// quoting their source doc.

declare const data: Flow[]
export { data }

const FLOWS = '../../../../docs/domain/flows/*.json'
const CONTEXTS = '../../../../docs/domain/contexts/*/*.md'
const ELSEWHERE = '../../../../docs/**/*.{md,json}'
const SUFFIX = '.flow.json'

const read = (file: string) => fs.readFileSync(file, 'utf-8')
const pagePath = (docs: string, file: string) => '/' + path.relative(docs, file).split(path.sep).join('/').replace(/(README)?\.md$/, '')
const integrationId = (docs: string, file: string) => path.relative(docs, file).split(path.sep).join('/').slice(0, -SUFFIX.length)

function integrationFlows(docs: string): string[] {
  const readme = path.join(docs, 'domain', 'flows', 'README.md')
  if (!fs.existsSync(readme)) return []
  const found: string[] = []
  for (const line of read(readme).split('\n').filter((l) => l.trim().startsWith('|'))) {
    for (const { target, anchor } of links(line)) {
      const file = target.endsWith(SUFFIX)
        ? path.resolve(path.dirname(readme), target)
        : anchor && fs.existsSync(path.join(docs, anchor + SUFFIX)) ? path.join(docs, anchor + SUFFIX) : null
      if (file && fs.existsSync(file) && !found.includes(file)) found.push(file)
    }
  }
  return found
}

function contextBullets(files: string[]): Map<string, string[]> {
  const bullets = new Map<string, string[]>()
  for (const f of files.filter((f) => f.endsWith('.md') && f.includes(`${path.sep}contexts${path.sep}`))) {
    const ctx = path.basename(path.dirname(f))
    if (path.basename(f, '.md') === ctx) bullets.set(ctx, decisionBullets(read(f)))
  }
  return bullets
}

function toFlow(docs: string, file: string, raw: any, id: string, kind: Flow['kind'], quoted: (r: any) => QuotedRule): Flow {
  return {
    id,
    kind,
    back: { link: '/domain/flows/', label: 'All flows' },
    title: raw.title,
    summary: raw.summary,
    participants: raw.participants.map((p: any) => ({
      ...p,
      integration: p.integration ? integrationId(docs, path.resolve(path.dirname(file), p.integration)) : undefined,
    })),
    lifecycles: raw.lifecycles ?? [],
    scenarios: raw.scenarios.map((sc: any) => ({
      ...sc,
      examples: sc.examples ?? [],
      steps: sc.steps.map((st: any) => ({ ...st, changes: st.changes ?? [], rules: mergeRules((st.rules ?? []).map(quoted)) })),
    })),
  }
}

function domainFlow(docs: string, file: string, bullets: Map<string, string[]>): Flow {
  return toFlow(docs, file, JSON.parse(read(file)), path.basename(file, '.json'), 'domain', (r) => ({
    source: r.context,
    quote: r.quote,
    text: (bullets.get(r.context) ?? []).find((b) => b.includes(plain(r.quote))) ?? null,
    link: `/domain/contexts/${r.context}/${r.context}`,
  }))
}

function integrationFlow(docs: string, file: string): Flow {
  const raw = JSON.parse(read(file))
  const doc = path.resolve(path.dirname(file), raw.source ?? '')
  const statements = fs.existsSync(doc) ? docStatements(read(doc)) : []
  return toFlow(docs, file, raw, integrationId(docs, file), 'integration', (r) => ({
    source: path.basename(doc),
    quote: r.quote,
    text: statements.find((s) => s.includes(plain(r.quote))) ?? null,
    link: pagePath(docs, doc),
  }))
}

export default defineLoader({
  watch: [FLOWS, CONTEXTS, ELSEWHERE],
  load(watched): Flow[] {
    const files = [...new Set(watched)]
    const root = files.map((f) => f.match(/^(.*[\\/]docs)[\\/]domain[\\/]/)?.[1]).find(Boolean)
    if (!root) return []
    const docs = path.resolve(root)
    const bullets = contextBullets(files)
    const domain = files
      .filter((f) => f.endsWith('.json') && f.includes(`${path.sep}domain${path.sep}flows${path.sep}`) && !path.basename(f).startsWith('_'))
      .sort()
      .map((f) => domainFlow(docs, f, bullets))
    return [...domain, ...integrationFlows(docs).map((f) => integrationFlow(docs, f))]
  },
})
