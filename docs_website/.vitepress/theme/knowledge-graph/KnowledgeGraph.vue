<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { withBase } from 'vitepress'
import { data } from './graph.data.ts'
import type { GraphEdge, GraphNode, NodeType } from './types.ts'
import './knowledge-graph.css'

const TYPES: { type: NodeType; name: string }[] = [
  { type: 'context', name: 'Contexts' },
  { type: 'flow', name: 'Flows' },
  { type: 'party', name: 'Outside parties' },
  { type: 'component', name: 'Components' },
  { type: 'adr', name: 'ADRs' },
  { type: 'arc42', name: 'arc42' },
  { type: 'message', name: 'Messages' },
  { type: 'decision', name: 'Business decisions' },
  { type: 'term', name: 'Glossary terms' },
  { type: 'doc', name: 'Other docs' },
]
const OVERVIEW: NodeType[] = ['context', 'flow', 'party', 'component']

const VERBS: Record<string, [string, string]> = {
  cites: ['Cites', 'Cited by'],
  quotes: ['Quotes', 'Quoted by'],
  shows: ['Shows', 'Shown in'],
  links: ['Links to', 'Linked from'],
  mentions: ['Mentions', 'Mentioned in'],
  implements: ['Implements', 'Implemented by'],
  involves: ['Involves', 'Involved in'],
  pictures: ['Pictures', 'Pictured by'],
  drills_into: ['Drills into', 'Drilled into from'],
  amends: ['Amends', 'Amended by'],
  supersedes: ['Supersedes', 'Superseded by'],
  decides: ['Decides', 'Decided by'],
  defined_in: ['Defined in', 'Defines'],
  part_of: ['Part of', 'Contains'],
  sends: ['Sends', 'Sent by'],
  receives: ['Sent to', 'Receives'],
  calls: ['Calls', 'Called by'],
  uses: ['Uses', 'Used by'],
  talks_to: ['Talks to', 'Talked to by'],
  upstream_of: ['Upstream of', 'Downstream of'],
  exchanges: ['Exchanges messages with', 'Exchanges messages with'],
}

const nodes = new Map<string, GraphNode>(data.nodes.map((n) => [n.id, n]))
const out = new Map<string, GraphEdge[]>()
const inc = new Map<string, GraphEdge[]>()
for (const e of data.edges) {
  if (!out.has(e.source)) out.set(e.source, [])
  if (!inc.has(e.target)) inc.set(e.target, [])
  out.get(e.source)!.push(e)
  inc.get(e.target)!.push(e)
}
const degree = (id: string) => (out.get(id)?.length ?? 0) + (inc.get(id)?.length ?? 0)

const selected = ref<string | null>(null)
const visible = ref<Set<NodeType>>(new Set(TYPES.map((t) => t.type).filter((t) => t !== 'doc')))
const depth = ref(1)
const query = ref('')
const container = ref<HTMLElement | null>(null)
const cy = shallowRef<any>(null)

const counts = computed(() => {
  const c: Record<string, number> = {}
  for (const n of data.nodes) c[n.type] = (c[n.type] ?? 0) + 1
  return c
})

const hits = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (q.length < 2) return []
  return data.nodes
    .filter((n) => n.label.toLowerCase().includes(q) || n.id.toLowerCase().includes(q) ||
      n.aliases?.some((a) => a.toLowerCase().includes(q)))
    .sort((a, b) => TYPES.findIndex((t) => t.type === a.type) - TYPES.findIndex((t) => t.type === b.type)
      || a.label.length - b.label.length)
    .slice(0, 12)
})

const current = computed(() => (selected.value ? nodes.get(selected.value) ?? null : null))

const groups = computed(() => {
  const id = selected.value
  if (!id) return []
  const byVerb = new Map<string, { node: GraphNode; edge: GraphEdge }[]>()
  const add = (verb: string, other: string, edge: GraphEdge) => {
    const node = nodes.get(other)
    if (!node) return
    if (!byVerb.has(verb)) byVerb.set(verb, [])
    byVerb.get(verb)!.push({ node, edge })
  }
  for (const e of out.get(id) ?? []) add(VERBS[e.type]?.[0] ?? e.type, e.target, e)
  for (const e of inc.get(id) ?? []) add(VERBS[e.type]?.[1] ?? e.type, e.source, e)
  return [...byVerb.entries()].map(([verb, list]) => ({
    verb,
    list: list.sort((a, b) => a.node.type.localeCompare(b.node.type) || a.node.label.localeCompare(b.node.label)),
  }))
})

function docUrl(n: GraphNode): string | null {
  if (n.type === 'flow') return withBase(`/domain/flows/viewer#${n.id.slice('flow:'.length)}`)
  if (!n.path?.endsWith('.md')) return null
  const page = '/' + n.path.replace(/(README)?\.md$/, '')
  return withBase(page) + (n.anchor ? `#${n.anchor}` : '')
}

function neighbourhood(id: string, d: number): Set<string> {
  const keep = new Set([id])
  let frontier = [id]
  for (let i = 0; i < d; i++) {
    const next: string[] = []
    for (const cur of frontier) {
      for (const e of [...(out.get(cur) ?? []), ...(inc.get(cur) ?? [])]) {
        const other = e.source === cur ? e.target : e.source
        const n = nodes.get(other)
        if (!n || keep.has(other) || !visible.value.has(n.type)) continue
        keep.add(other)
        next.push(other)
      }
    }
    frontier = next
  }
  return keep
}

function elements() {
  const ids = selected.value
    ? neighbourhood(selected.value, depth.value)
    : new Set(data.nodes.filter((n) => OVERVIEW.includes(n.type) && visible.value.has(n.type)).map((n) => n.id))
  const els: any[] = []
  for (const id of ids) {
    const n = nodes.get(id)!
    const label = n.label.length > 42 ? n.label.slice(0, 40) + '…' : n.label
    els.push({ data: { id, label, type: n.type, size: 14 + Math.min(34, Math.sqrt(degree(id)) * 3.2) } })
  }
  for (const e of data.edges) {
    if (ids.has(e.source) && ids.has(e.target)) {
      els.push({ data: { id: `${e.source}|${e.type}|${e.target}`, source: e.source, target: e.target, type: e.type, basis: e.basis, verb: VERBS[e.type]?.[0] ?? e.type } })
    }
  }
  return els
}

function palette() {
  const style = getComputedStyle(container.value!)
  const v = (name: string) => style.getPropertyValue(name).trim()
  return {
    ink: v('--kg-ink'), muted: v('--kg-muted'), line: v('--kg-line'), bg: v('--kg-bg'),
    type: Object.fromEntries(TYPES.map((t) => [t.type, v(`--kg-${t.type}`)])),
  }
}

function stylesheet() {
  const p = palette()
  return [
    { selector: 'node', style: {
      'background-color': (el: any) => p.type[el.data('type')],
      width: 'data(size)', height: 'data(size)',
      label: 'data(label)', color: p.ink, 'font-size': 10, 'font-family': 'Inter, system-ui, sans-serif',
      'text-valign': 'bottom', 'text-margin-y': 3, 'text-wrap': 'ellipsis', 'text-max-width': 140,
      'text-background-color': p.bg, 'text-background-opacity': 0.75, 'text-background-padding': 1,
      'border-width': 0,
    } },
    { selector: 'node[type = "decision"], node[type = "message"], node[type = "term"], node[type = "doc"]', style: { shape: 'round-rectangle' } },
    { selector: 'node[type = "flow"]', style: { shape: 'diamond' } },
    { selector: 'node[type = "party"]', style: { shape: 'hexagon' } },
    { selector: 'node:selected, node.focus', style: { 'border-width': 3, 'border-color': p.ink } },
    { selector: 'edge', style: {
      width: 1, 'line-color': p.line, 'target-arrow-color': p.line, 'target-arrow-shape': 'triangle',
      'arrow-scale': 0.6, 'curve-style': 'bezier', opacity: 0.8,
    } },
    { selector: 'edge[basis = "inferred"]', style: { 'line-style': 'dashed' } },
    { selector: 'edge.labelled', style: { label: 'data(verb)', 'font-size': 8, color: p.muted, 'text-rotation': 'autorotate', 'text-background-color': p.bg, 'text-background-opacity': 0.8 } },
    { selector: '.faded', style: { opacity: 0.15 } },
  ]
}

function render() {
  if (!cy.value) return
  const c = cy.value
  c.elements().remove()
  c.add(elements())
  const focus = selected.value
  if (focus) {
    c.getElementById(focus).addClass('focus')
    if (c.edges().length <= 60) c.edges().addClass('labelled')
  }
  const layout = focus && c.nodes().length < 60
    ? { name: 'concentric', concentric: (n: any) => (n.id() === focus ? 2 : 1), levelWidth: () => 1, minNodeSpacing: 90, animate: false }
    : { name: 'fcose', quality: 'default', animate: false, randomize: true, nodeRepulsion: 9000, idealEdgeLength: 90, nodeSeparation: 80 }
  c.layout(layout).run()
  c.fit(undefined, 40)
  if (c.zoom() > 1.1) {
    c.zoom(1.1)
    c.center()
  }
}

function select(id: string | null) {
  selected.value = id
  query.value = ''
  const hash = id ? `#node=${encodeURIComponent(id)}` : ' '
  history.replaceState(null, '', hash === ' ' ? location.pathname : hash)
}

function toggle(t: NodeType) {
  const s = new Set(visible.value)
  s.has(t) ? s.delete(t) : s.add(t)
  visible.value = s
}

let theme: MutationObserver | null = null

onMounted(async () => {
  const [{ default: cytoscape }, { default: fcose }] = await Promise.all([
    import('cytoscape'),
    import('cytoscape-fcose'),
  ])
  cytoscape.use(fcose)
  const fromHash = decodeURIComponent(location.hash.replace(/^#node=/, ''))
  if (fromHash && nodes.has(fromHash)) selected.value = fromHash
  cy.value = cytoscape({
    container: container.value,
    style: stylesheet(),
    wheelSensitivity: 0.25,
    minZoom: 0.1,
    maxZoom: 3,
  })
  cy.value.on('tap', 'node', (ev: any) => select(ev.target.id()))
  cy.value.on('mouseover', 'node', (ev: any) => {
    const n = ev.target
    cy.value.elements().not(n.closedNeighborhood()).addClass('faded')
  })
  cy.value.on('mouseout', 'node', () => cy.value.elements().removeClass('faded'))
  render()
  theme = new MutationObserver(() => cy.value?.style(stylesheet()))
  theme.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
})

onBeforeUnmount(() => {
  theme?.disconnect()
  cy.value?.destroy()
})

watch([selected, visible, depth], render)
</script>

<template>
  <div class="kg">
    <header class="kg-head">
      <h1 class="kg-title">Knowledge graph</h1>
      <p class="kg-lede">
        Everything the docs connect: contexts with their messages and rules, the parties outside them,
        flows, components, ADRs and arc42. Built from <code>docs/</code> on every build, never edited by
        hand; agents query the same graph with <code>docs_graph.py</code>. Dashed connections are
        inferred from free text and can be missing or wrong.
      </p>
    </header>

    <div class="kg-grid">
      <section class="kg-main">
        <div class="kg-controls">
          <div class="kg-search">
            <input v-model="query" type="search" placeholder="Find a context, term, ADR, party…" aria-label="Find a node" />
            <ul v-if="hits.length" class="kg-hits">
              <li v-for="n in hits" :key="n.id">
                <button type="button" @click="select(n.id)">
                  <span class="kg-dot" :style="{ background: `var(--kg-${n.type})` }" />
                  <span class="kg-hit-label">{{ n.label }}</span>
                  <span class="kg-hit-type">{{ n.type }}</span>
                </button>
              </li>
            </ul>
          </div>
          <button v-if="selected" type="button" class="kg-btn" @click="select(null)">Overview</button>
          <div v-if="selected" class="kg-depth" role="group" aria-label="How far out to show">
            <span>Show</span>
            <button type="button" :aria-pressed="depth === 1" @click="depth = 1">Direct connections</button>
            <button type="button" :aria-pressed="depth === 2" @click="depth = 2">Two steps out</button>
          </div>
        </div>
        <div class="kg-chips" role="group" aria-label="Node types">
          <button
            v-for="t in TYPES" :key="t.type" type="button" class="kg-chip"
            :aria-pressed="visible.has(t.type)"
            :disabled="!selected && !OVERVIEW.includes(t.type)"
            @click="toggle(t.type)"
          >
            <span class="kg-dot" :style="{ background: `var(--kg-${t.type})` }" />
            {{ t.name }} <span class="kg-count">{{ counts[t.type] ?? 0 }}</span>
          </button>
        </div>
        <div ref="container" class="kg-canvas" />
        <p class="kg-hint">
          {{ selected
            ? depth === 1
              ? 'Showing the selected node and what it is directly connected to.'
              : 'Showing the selected node, what it is connected to, and what those are connected to.'
            : 'Overview: contexts, flows, outside parties and components. Pick a node to see everything around it.' }}
          Hover dims the rest; click a node to focus it.
        </p>
      </section>

      <aside class="kg-panel">
        <template v-if="current">
          <div class="kg-type">
            <span class="kg-dot" :style="{ background: `var(--kg-${current.type})` }" />
            {{ TYPES.find((t) => t.type === current!.type)?.name }}
            <span v-if="current.status" class="kg-status">{{ current.status }}</span>
            <span v-if="current.kind" class="kg-status">{{ current.kind }}</span>
          </div>
          <h2 class="kg-name">{{ current.label }}</h2>
          <p v-if="current.text && current.text !== current.label" class="kg-text">{{ current.text }}</p>
          <p v-if="current.aliases?.length" class="kg-meta">Also called: {{ current.aliases.join(', ') }}</p>
          <p v-if="current.scenarios?.length" class="kg-meta">Scenarios: {{ current.scenarios.join(' · ') }}</p>
          <a v-if="docUrl(current)" class="kg-open" :href="docUrl(current)!">Open in the docs →</a>
          <p class="kg-id"><code>{{ current.id }}</code></p>
          <div v-for="g in groups" :key="g.verb" class="kg-group">
            <h3>{{ g.verb }} <span class="kg-count">{{ g.list.length }}</span></h3>
            <ul>
              <li v-for="{ node: n, edge: e } in g.list" :key="n.id + e.type">
                <button type="button" @click="select(n.id)">
                  <span class="kg-dot" :style="{ background: `var(--kg-${n.type})` }" />
                  <span>
                    {{ n.label }}
                    <span v-if="e.pattern" class="kg-note">{{ e.pattern }}</span>
                    <span v-if="e.basis === 'inferred'" class="kg-note">inferred</span>
                  </span>
                </button>
              </li>
            </ul>
          </div>
        </template>
        <template v-else>
          <h2 class="kg-name">{{ data.nodes.length }} nodes, {{ data.edges.length }} edges</h2>
          <p class="kg-text">
            Pick a node in the map or search for one. The panel lists every connection it has, each a
            link to follow, and opens the doc it comes from.
          </p>
        </template>
      </aside>
    </div>
  </div>
</template>
