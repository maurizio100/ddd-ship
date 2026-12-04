<script setup lang="ts">
import { computed } from 'vue'
import type { Flow, Message, Scenario, Step } from './types.ts'
import { MESSAGE_KINDS, clip, dash, fitText } from './view.ts'

const props = defineProps<{
  flow: Flow
  scenario: Scenario
  step: Step
  shown: number
  moving: { k: number; p: number } | null
  used: Set<string>
  active: Set<string>
}>()
const emit = defineEmits<{ open: [id: string | undefined] }>()

const W = 176
const H = 62
const at = computed(() => Object.fromEntries(props.flow.participants.map((p) => [p.id, p.at])))

const baseEdges = computed(() => {
  const seen = new Set<string>()
  const out: { x1: number; y1: number; x2: number; y2: number }[] = []
  for (const st of props.scenario.steps) for (const m of st.messages) {
    const key = [m.from, m.to].sort().join('|')
    if (seen.has(key) || m.from === m.to) continue
    seen.add(key)
    const a = at.value[m.from], b = at.value[m.to]
    out.push({ x1: a[0], y1: a[1], x2: b[0], y2: b[1] })
  }
  return out
})

function edgePoint(c: [number, number], t: [number, number]) {
  const dx = t[0] - c[0], dy = t[1] - c[1]
  if (!dx && !dy) return { x: c[0], y: c[1] }
  const f = Math.min(dx ? (W / 2 + 4) / Math.abs(dx) : Infinity, dy ? (H / 2 + 4) / Math.abs(dy) : Infinity)
  return { x: c[0] + dx * f, y: c[1] + dy * f }
}

function segment(m: Message) {
  const A = at.value[m.from], B = at.value[m.to]
  const dx = B[0] - A[0], dy = B[1] - A[1], len = Math.hypot(dx, dy) || 1
  const off = (m.from < m.to ? 1 : -1) * 6
  const nx = (-dy / len) * off, ny = (dx / len) * off
  const p = edgePoint(A, B), q = edgePoint(B, A)
  return { x1: p.x + nx, y1: p.y + ny, x2: q.x + nx, y2: q.y + ny }
}

const messages = computed(() =>
  props.step.messages.map((m, k) => {
    const s = segment(m)
    const mv = props.moving?.k === k ? props.moving.p : null
    return {
      ...s, m, k,
      visible: k < props.shown || mv !== null,
      opacity: mv ?? 1,
      badge: { x: (s.x1 + s.x2) / 2, y: (s.y1 + s.y2) / 2 },
      packet: mv !== null ? { x: s.x1 + (s.x2 - s.x1) * mv, y: s.y1 + (s.y2 - s.y1) * mv } : null,
    }
  }),
)

const label = computed(() => {
  const mm = messages.value.find((x) => x.packet)
  if (!mm) return null
  const text = clip(mm.m.text, 58)
  return { x: (mm.x1 + mm.x2) / 2, y: (mm.y1 + mm.y2) / 2 - 22, w: Math.min(text.length * 6.9 + 18, 420), text, kind: mm.m.kind }
})

const foreignX = computed(() => {
  const xs = props.flow.participants.filter((p) => p.kind === 'foreign').map((p) => p.at[0] - W / 2)
  return xs.length ? Math.min(...xs) - 22 : null
})
</script>

<template>
  <svg class="fv-map" viewBox="0 0 1000 550" role="img" aria-label="Participants with the current step's messages">
    <defs>
      <marker v-for="k in MESSAGE_KINDS" :key="k" :id="`fv-ah-${k}`" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
        <path d="M0,0 L10,5 L0,10 z" :class="`fill-${k}`" />
      </marker>
    </defs>
    <g v-if="foreignX !== null">
      <line :x1="foreignX" y1="20" :x2="foreignX" y2="530" class="fv-zoneline" />
      <text :x="foreignX + 10" y="34" class="fv-zone">Foreign systems</text>
    </g>
    <line v-for="(e, i) in baseEdges" :key="'b' + i" v-bind="e" class="fv-edge-base" />
    <g v-for="p in flow.participants" :key="p.id" class="fv-node" :class="[p.kind, { dim: !used.has(p.id), active: active.has(p.id), linked: p.integration }]" @click="emit('open', p.integration)">
      <rect :x="p.at[0] - W / 2" :y="p.at[1] - H / 2" :width="W" :height="H" :rx="p.kind === 'actor' ? 29 : 6" />
      <text :x="p.at[0]" :y="p.at[1] - 7" text-anchor="middle" class="fv-nl" :textLength="fitText(p.name, W - 12)" lengthAdjust="spacingAndGlyphs">{{ p.name }}</text>
      <text :x="p.at[0]" :y="p.at[1] + 14" text-anchor="middle" class="fv-ns" :textLength="(p.note?.length ?? 0) * 6 > W - 12 ? W - 12 : undefined" lengthAdjust="spacingAndGlyphs">{{ p.note }}</text>
      <text v-if="p.integration" :x="p.at[0]" :y="p.at[1] + H / 2 + 16" text-anchor="middle" class="fv-link">↗ integration flow</text>
      <title>{{ p.name }}{{ p.note ? ': ' + p.note : '' }}{{ p.integration ? ' · click to open its integration flow' : '' }}</title>
    </g>
    <g v-for="x in messages" :key="'m' + x.k">
      <line v-if="x.visible" :x1="x.x1" :y1="x.y1" :x2="x.x2" :y2="x.y2" class="fv-edge" :class="`stroke-${x.m.kind}`" :stroke-dasharray="dash(x.m.kind)" :marker-end="`url(#fv-ah-${x.m.kind})`" :opacity="x.opacity" />
    </g>
    <g v-for="x in messages" :key="'n' + x.k">
      <g v-if="x.k < shown" class="fv-badge">
        <circle :cx="x.badge.x" :cy="x.badge.y" r="10" :class="`fill-${x.m.kind}`" />
        <text :x="x.badge.x" :y="x.badge.y">{{ x.k + 1 }}</text>
        <title>{{ x.k + 1 }}. {{ x.m.text }}</title>
      </g>
      <circle v-if="x.packet" :cx="x.packet.x" :cy="x.packet.y" r="6" :class="`fill-${x.m.kind}`" />
    </g>
    <g v-if="label" class="fv-lbl">
      <rect :x="label.x - label.w / 2" :y="label.y - 12" :width="label.w" height="24" rx="4" :class="`stroke-${label.kind}`" />
      <text :x="label.x" :y="label.y">{{ label.text }}</text>
    </g>
  </svg>
</template>
