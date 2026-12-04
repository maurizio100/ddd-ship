// How a flow's quotes are read from Markdown. jarvis-tooling's check-docs.py applies the same rules;
// tests/fixtures/flow-text in jarvis keeps the two in step.

const LINK = /\[([^\]]*)\]\(([^)\s]+)\)/g
const LIST_ITEM = /^(?:[-*+]|\d+[.)])\s+/
const TABLE_RULE = /^\|[\s:|-]+\|$/
const EMPHASIS = /\*\*|__|`|(?<![\p{L}\p{N}_])[*_](?=\S)|(?<=\S)[*_](?![\p{L}\p{N}_])/gu

export function plain(text: string): string {
  return text.replace(LINK, '$1').replace(EMPHASIS, '').replace(/\s+/g, ' ').trim()
}

function lines(src: string): string[] {
  return src.replace(/<!--[\s\S]*?-->/g, (c) => c.replace(/[^\n]/g, '')).split('\n')
}

export function links(line: string): { target: string; anchor: string }[] {
  return [...line.matchAll(LINK)].map((m) => {
    const [target, anchor = ''] = m[2].split('#')
    return { target, anchor }
  })
}

export function decisionBullets(src: string): string[] {
  const bullets: string[][] = []
  let inside = false
  let current: string[] | null = null
  for (const line of lines(src)) {
    if (line.startsWith('## ')) {
      inside = line.slice(3).trim().toLowerCase() === 'business decisions'
      current = null
    } else if (!inside) {
      continue
    } else if (line.startsWith('- ')) {
      current = [line.slice(2).trim()]
      bullets.push(current)
    } else if (current && /^\s/.test(line) && line.trim()) {
      current.push(line.trim())
    } else {
      current = null
    }
  }
  return bullets.map((b) => plain(b.join(' ')))
}

export function docStatements(src: string): string[] {
  const out: (string | string[])[] = []
  let current: string[] | null = null
  let fenced = false
  for (const line of lines(src)) {
    let s = line.trim()
    if (s.startsWith('```') || s.startsWith('~~~')) {
      fenced = !fenced
      current = null
      continue
    }
    if (fenced) continue
    if (s.startsWith('>')) s = s.replace(/^>+/, '').trim()
    if (!s || s.startsWith('#') || s.startsWith(':::')) {
      current = null
    } else if (s.startsWith('|')) {
      current = null
      if (!TABLE_RULE.test(s)) out.push(plain(s.replace(/^\||\|$/g, '').split('|').map((c) => c.trim()).filter(Boolean).join(' · ')))
    } else if (LIST_ITEM.test(s) || current === null) {
      current = [s.replace(LIST_ITEM, '')]
      out.push(current)
    } else {
      current.push(s)
    }
  }
  return out.map((x) => (typeof x === 'string' ? x : plain(x.join(' '))))
}
