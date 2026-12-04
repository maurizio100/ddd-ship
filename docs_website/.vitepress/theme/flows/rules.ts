import { plain } from './markdown.ts'
import type { Rule } from './types.ts'

export interface QuotedRule { source: string; quote: string; text: string | null; link: string }

// One card per statement a step quotes: several quotes from the same statement share it, each marked.
export function mergeRules(rules: QuotedRule[]): Rule[] {
  const cards: Rule[] = []
  for (const r of rules) {
    const quote = plain(r.quote)
    const same = r.text ? cards.find((c) => c.text === r.text && c.source === r.source) : undefined
    const card = same ?? { source: r.source, quotes: [], text: r.text, marks: [], link: r.link }
    card.quotes.push(r.quote)
    const at = r.text ? r.text.indexOf(quote) : -1
    if (at >= 0) card.marks.push([at, at + quote.length])
    if (!same) cards.push(card)
  }
  for (const c of cards) c.marks.sort((a, b) => a[0] - b[0])
  return cards
}

export function segments(text: string, marks: [number, number][] = []): { t: string; hit: boolean }[] {
  const out: { t: string; hit: boolean }[] = []
  let i = 0
  for (const [a, b] of marks) {
    if (a < i) continue
    if (a > i) out.push({ t: text.slice(i, a), hit: false })
    out.push({ t: text.slice(a, b), hit: true })
    i = b
  }
  if (i < text.length) out.push({ t: text.slice(i), hit: false })
  return out
}
