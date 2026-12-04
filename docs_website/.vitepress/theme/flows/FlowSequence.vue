<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { Flow, Scenario, Tone } from './types.ts'
import { toneOf, type Snapshot } from './snapshots.ts'
import { MESSAGE_KINDS, clip, dash, fitText, reducedMotion } from './view.ts'

const props = defineProps<{
  flow: Flow
  scenario: Scenario
  states: Snapshot[]
  stIdx: number
  shown: number
  moving: { k: number; p: number } | null
  settled: boolean
  used: Set<string>
  active: Set<string>
  visible: boolean
}>()
const emit = defineEmits<{ go: [i: number]; open: [id: string | undefined] }>()

const HEAD_H = 74, HDR = 30, ROW = 34, NROW = 26
const box = ref<HTMLElement | null>(null)
const boxW = ref(900)
let ro: ResizeObserver | null = null

const primary = computed(() => props.flow.lifecycles.find((l) => l.primary))
const lanes = computed(() =>
  props.flow.participants.filter((p) => props.used.has(p.id)).sort((a, b) => a.at[0] - b.at[0] || a.at[1] - b.at[1]),
)
const laneW = computed(() => Math.max(98, Math.floor((boxW.value - 2) / Math.max(1, lanes.value.length))))
const width = computed(() => lanes.value.length * laneW.value)
const laneX = (id: string) => lanes.value.findIndex((p) => p.id === id) * laneW.value + laneW.value / 2
const laneOf = (name?: string) => props.flow.participants.find((p) => p.name === name)?.id

// The state changes a step makes, as pills on the lane of the context that owns each lifecycle.
function notesFor(i: number): { lane: string; text: string; tone: Tone }[] {
  const a = i > 0 ? props.states[i - 1] : null, b = props.states[i]
  const out: { lane: string; text: string; tone: Tone }[] = []
  const pl = primary.value
  const fresh = b.trail.slice(a ? a.trail.length : 0)
  if (pl && fresh.length) {
    const lane = laneOf(pl.context)
    if (lane) out.push({ lane, text: `${pl.name} → ${fresh.join(' → ')}`, tone: toneOf(props.flow.lifecycles, pl.id, fresh[fresh.length - 1]) })
  }
  for (const o of b.objects.values()) {
    if (o.lifecycle === pl?.id) continue
    const p = a?.objects.get(o.id)
    if (p && p.state === o.state) continue
    const tone = toneOf(props.flow.lifecycles, o.lifecycle, o.state)
    if (tone === 'neutral') continue
    const lane = laneOf(props.flow.lifecycles.find((l) => l.id === o.lifecycle)?.context)
    if (lane) out.push({ lane, text: `${o.id}: ${o.state}${o.note ? ' · ' + o.note : ''}`, tone })
  }
  return out
}

const seq = computed(() => {
  let y = 6
  const bands = props.scenario.steps.map((st, i) => {
    const top = y
    y += HDR
    const arrows = st.messages.map((m, k) => {
      const x1 = laneX(m.from), x2 = laneX(m.to), dir = x2 > x1 ? 1 : -1, ay = y + 24
      const text = `${k + 1}. ${clip(m.text, 72)}`, tw = text.length * 6.4 + 6
      let tx = x1 + dir * 8, anchor: 'start' | 'end' = dir > 0 ? 'start' : 'end'
      if (anchor === 'start' && tx + tw > width.value - 4) { anchor = 'end'; tx = width.value - 4 }
      if (anchor === 'end' && tx - tw < 4) { anchor = 'start'; tx = 4 }
      y += ROW
      return { m, k, x1, x2: x2 - dir * 2, ay, tx, anchor, text }
    })
    const perLane: Record<string, number> = {}
    const notes = notesFor(i).map((n) => {
      const row = (perLane[n.lane] = (perLane[n.lane] ?? -1) + 1)
      const w = n.text.length * 6.3 + 18
      const x = Math.min(Math.max(laneX(n.lane), w / 2 + 3), width.value - w / 2 - 3)
      return { x, y: y + 16 + row * NROW, w, text: n.text, tone: n.tone }
    })
    const rowsUsed = Math.max(0, ...Object.values(perLane).map((r) => r + 1))
    if (rowsUsed) y += rowsUsed * NROW + 6
    y += 10
    return { i, top, h: y - top - 4, title: st.title, arrows, notes, phase: i < props.stIdx ? 'past' : i === props.stIdx ? 'cur' : 'future' }
  })
  return { bands, h: y + 6 }
})

function arrowState(i: number, k: number) {
  if (i !== props.stIdx) return { visible: true, opacity: 1, packet: null as null | number }
  const mv = props.moving?.k === k ? props.moving.p : null
  return { visible: k < props.shown || mv !== null, opacity: mv ?? 1, packet: mv }
}

function scrollToStep() {
  const band = seq.value.bands[props.stIdx]
  if (props.visible && box.value && band) box.value.scrollTo({ top: Math.max(0, band.top - 6), behavior: reducedMotion() ? 'auto' : 'smooth' })
}
watch(() => [props.stIdx, props.scenario, props.visible], () => nextTick(scrollToStep))

onMounted(() => {
  ro = new ResizeObserver(() => { if (box.value?.clientWidth) boxW.value = box.value.clientWidth })
  if (box.value) ro.observe(box.value)
})
onBeforeUnmount(() => ro?.disconnect())
</script>

<template>
  <div ref="box" class="fv-seq">
    <svg class="fv-seqhead" :width="width" :height="HEAD_H" :viewBox="`0 0 ${width} ${HEAD_H}`">
      <rect x="0" y="0" :width="width" :height="HEAD_H" class="fv-headbg" />
      <g v-for="p in lanes" :key="p.id" class="fv-node" :class="[p.kind, { active: active.has(p.id), linked: p.integration }]" @click="emit('open', p.integration)">
        <rect :x="laneX(p.id) - laneW / 2 + 5" y="16" :width="laneW - 10" height="50" :rx="p.kind === 'actor' ? 25 : 6" />
        <text :x="laneX(p.id)" y="41" text-anchor="middle" dominant-baseline="central" class="fv-nl fv-nl-s" :textLength="fitText(p.name, laneW - 20)" lengthAdjust="spacingAndGlyphs">{{ p.name }}</text>
        <title>{{ p.name }}{{ p.note ? ': ' + p.note : '' }}</title>
      </g>
      <line x1="0" :y1="HEAD_H - 0.5" :x2="width" :y2="HEAD_H - 0.5" class="fv-headline" />
    </svg>
    <svg class="fv-seqbody" :width="width" :height="seq.h" :viewBox="`0 0 ${width} ${seq.h}`">
      <defs>
        <marker v-for="k in MESSAGE_KINDS" :key="k" :id="`fv-sh-${k}`" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,0 L10,5 L0,10 z" :class="`fill-${k}`" />
        </marker>
      </defs>
      <rect v-for="b in seq.bands" :key="'band' + b.i" x="2" :y="b.top" :width="width - 4" :height="b.h" rx="6" class="fv-band" :class="b.phase" @click="emit('go', b.i)">
        <title>Step {{ b.i + 1 }}: {{ b.title }}</title>
      </rect>
      <line v-for="p in lanes" :key="'life' + p.id" :x1="laneX(p.id)" y1="0" :x2="laneX(p.id)" :y2="seq.h" class="fv-life" :class="[p.kind, { on: active.has(p.id) }]" />
      <g v-for="b in seq.bands" :key="'step' + b.i" class="fv-step" :class="b.phase">
        <text x="10" :y="b.top + 20" class="fv-stephdr">{{ b.i + 1 }}&#160;&#160;&#160;{{ b.title }}</text>
        <g v-for="a in b.arrows" :key="a.k" :opacity="arrowState(b.i, a.k).visible ? 1 : 0">
          <line :x1="a.x1" :y1="a.ay" :x2="a.x2" :y2="a.ay" class="fv-edge" :class="`stroke-${a.m.kind}`" :stroke-dasharray="dash(a.m.kind)" :marker-end="`url(#fv-sh-${a.m.kind})`" :opacity="arrowState(b.i, a.k).opacity" />
          <circle :cx="a.x1" :cy="a.ay" r="3.5" :class="`fill-${a.m.kind}`" />
          <text :x="a.tx" :y="a.ay - 8" :text-anchor="a.anchor" class="fv-flowlbl">{{ a.text }}<title>{{ a.m.text }}</title></text>
          <circle v-if="arrowState(b.i, a.k).packet !== null" :cx="a.x1 + (a.x2 - a.x1) * (arrowState(b.i, a.k).packet ?? 0)" :cy="a.ay" r="5.5" :class="`fill-${a.m.kind}`" />
        </g>
        <g v-if="b.phase !== 'cur' || settled">
          <g v-for="(n, j) in b.notes" :key="j" class="fv-note" :class="n.tone">
            <rect :x="n.x - n.w / 2" :y="n.y - 10" :width="n.w" height="20" rx="10" />
            <text :x="n.x" :y="n.y">{{ n.text }}</text>
          </g>
        </g>
      </g>
    </svg>
  </div>
</template>
