<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { withBase } from 'vitepress'
import { data as flows } from './flows.data'
import { snapshots } from './snapshots.ts'
import { useFlowPlayer } from './useFlowPlayer.ts'
import FlowMap from './FlowMap.vue'
import FlowSequence from './FlowSequence.vue'
import StepCard from './StepCard.vue'
import StatusCard from './StatusCard.vue'
import StateCards from './StateCards.vue'
import './flows.css'

const flowIdx = ref(0)
const scIdx = ref(0)
const stIdx = ref(0)
const view = ref<'map' | 'seq'>('map')

const flow = computed(() => flows[flowIdx.value])
const scenario = computed(() => flow.value.scenarios[scIdx.value])
const step = computed(() => scenario.value.steps[stIdx.value])
const primary = computed(() => flow.value.lifecycles.find((l) => l.primary))
const states = computed(() => snapshots(scenario.value, primary.value?.id))
const now = computed(() => states.value[stIdx.value])
const before = computed(() => (stIdx.value > 0 ? states.value[stIdx.value - 1] : null))

const player = useFlowPlayer(stIdx, () => scenario.value.steps.length, () => step.value.messages.length)
const { shown, moving, playing, settled } = player

const used = computed(() => new Set(scenario.value.steps.flatMap((st) => st.messages.flatMap((m) => [m.from, m.to]))))
const active = computed(() => {
  const s = new Set<string>()
  step.value.messages.forEach((m, k) => { if (k < shown.value || moving.value?.k === k) { s.add(m.from); s.add(m.to) } })
  return s
})
const hasLinks = computed(() => flow.value.participants.some((p) => p.integration))

function selectFlow(i: number) { player.stop(); flowIdx.value = i; scIdx.value = 0; stIdx.value = 0 }
function selectScenario(i: number) { player.stop(); scIdx.value = i; stIdx.value = 0 }
function flowFromHash() {
  const i = flows.findIndex((f) => f.id === decodeURIComponent(location.hash.slice(1)))
  if (i >= 0 && i !== flowIdx.value) selectFlow(i)
}
function openFlow(id?: string) {
  if (id && flows.some((f) => f.id === id)) location.hash = encodeURIComponent(id).replace(/%2F/g, '/')
}

function setView(v: 'map' | 'seq') {
  view.value = v
  try { localStorage.setItem('flow-viewer-view', v) } catch { /* storage unavailable */ }
}
function onKey(e: KeyboardEvent) {
  const t = e.target as HTMLElement | null
  if (t && t.closest('input, textarea, select, [contenteditable]')) return
  if (e.key === 'ArrowRight') player.next()
  if (e.key === 'ArrowLeft') player.prev()
}

watch([flowIdx, scIdx, stIdx], () => player.animate())

onMounted(() => {
  try { const v = localStorage.getItem('flow-viewer-view'); if (v === 'map' || v === 'seq') view.value = v } catch { /* storage unavailable */ }
  window.addEventListener('keydown', onKey)
  window.addEventListener('hashchange', flowFromHash)
  flowFromHash()
  player.animate(false)
  setTimeout(() => player.animate(), 300)
})
onBeforeUnmount(() => {
  player.dispose()
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('hashchange', flowFromHash)
})
</script>

<template>
  <div class="fv">
    <header class="fv-head">
      <a class="fv-back" :href="withBase(flow.back.link)">← {{ flow.back.label }}</a>
      <h1 class="fv-title">{{ flow.title }}</h1>
      <p class="fv-lede">{{ flow.summary }}</p>
      <div class="fv-scen" role="tablist" aria-label="Scenario">
        <button v-for="(s, i) in flow.scenarios" :key="s.id" class="fv-tab" role="tab" :aria-selected="i === scIdx" :title="s.summary" @click="selectScenario(i)">{{ s.name }}</button>
      </div>
    </header>

    <div class="fv-grid">
      <section class="fv-panel fv-main">
        <div class="fv-controls">
          <button class="fv-btn" :disabled="stIdx === 0" @click="player.prev">← Back</button>
          <button class="fv-btn fv-primary" :disabled="stIdx === scenario.steps.length - 1" @click="player.next">Next →</button>
          <button class="fv-btn" @click="player.togglePlay">{{ playing ? '❚❚ Pause' : '▶ Play' }}</button>
          <button class="fv-btn" title="Replay this step" @click="player.animate()">↻ Replay</button>
          <div class="fv-dots">
            <button v-for="(st, i) in scenario.steps" :key="i" class="fv-dot" :class="{ done: i < stIdx, cur: i === stIdx }" :title="st.title" :aria-label="`Step ${i + 1}: ${st.title}`" @click="player.go(i)">{{ i + 1 }}</button>
          </div>
          <span class="fv-counter">{{ stIdx + 1 }} / {{ scenario.steps.length }}</span>
          <div class="fv-switch" role="group" aria-label="View">
            <button :aria-pressed="view === 'map'" @click="setView('map')">Map</button>
            <button :aria-pressed="view === 'seq'" @click="setView('seq')">Sequence</button>
          </div>
        </div>

        <div v-show="view === 'map'" class="fv-mapbox">
          <FlowMap :flow="flow" :scenario="scenario" :step="step" :shown="shown" :moving="moving" :used="used" :active="active" @open="openFlow" />
        </div>
        <FlowSequence v-show="view === 'seq'" :flow="flow" :scenario="scenario" :states="states" :st-idx="stIdx" :shown="shown" :moving="moving" :settled="settled" :used="used" :active="active" :visible="view === 'seq'" @go="player.go" @open="openFlow" />

        <div class="fv-legend">
          <span><i class="stroke-command" />Command</span>
          <span><i class="stroke-query" />Query</span>
          <span><i class="stroke-reply dashed" />Answer</span>
          <span><i class="stroke-event dotted" />Domain event</span>
          <span>{{ view === 'map' ? 'Dashed box: foreign system · faded box: not part of this scenario' + (hasLinks ? ' · ↗ opens its integration flow' : '') : 'Pills: state changes · click a step to jump there' }}</span>
        </div>
      </section>

      <aside class="fv-side">
        <StepCard :flow="flow" :scenario="scenario" :step="step" :st-idx="stIdx" />
        <StatusCard :primary="primary" :now="now" />
        <StateCards :flow="flow" :scenario="scenario" :now="now" :before="before" />
      </aside>
    </div>
  </div>
</template>
