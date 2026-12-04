import type { Change, Lifecycle, Scenario, Tone } from './types.ts'

export interface Obj { id: string; lifecycle: string; subject?: string; label?: string; state: string; note?: string; superseded?: boolean; order: number }
export interface Snapshot { objects: Map<string, Obj>; trail: string[]; examples: Record<string, string> }

// The state of everything after each step: changes apply in order and accumulate over the scenario.
export function snapshots(sc: Scenario, primaryId?: string): Snapshot[] {
  const out: Snapshot[] = []
  let cur: Snapshot = { objects: new Map(), trail: [], examples: Object.fromEntries(sc.examples.map((e) => [e.id, e.detail])) }
  let order = 0
  const apply = (c: Change) => {
    if (c.example) { cur.examples[c.example] = c.detail ?? ''; return }
    if (!c.object) return
    const prev = cur.objects.get(c.object)
    const o: Obj = prev ? { ...prev } : { id: c.object, lifecycle: c.lifecycle ?? '', state: '', order: order++ }
    if (c.lifecycle) o.lifecycle = c.lifecycle
    if (c.subject !== undefined) o.subject = c.subject
    if (c.label !== undefined) o.label = c.label
    if (c.state !== undefined) { o.state = c.state; o.note = c.note }
    else if (c.note !== undefined) o.note = c.note
    if (c.superseded) o.superseded = true
    cur.objects.set(o.id, o)
    if (c.state && o.lifecycle === primaryId) cur.trail.push(c.state)
  }
  for (const st of sc.steps) {
    cur = { objects: new Map(cur.objects), trail: [...cur.trail], examples: { ...cur.examples } }
    st.changes.forEach(apply)
    out.push(cur)
  }
  return out
}

export function toneOf(lifecycles: Lifecycle[], lifecycle: string, state: string): Tone {
  return lifecycles.find((l) => l.id === lifecycle)?.states.find((s) => s.name === state)?.tone ?? 'neutral'
}
