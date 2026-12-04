<script setup lang="ts">
import { computed } from 'vue'
import type { Flow, Scenario } from './types.ts'
import { toneOf, type Snapshot } from './snapshots.ts'

const props = defineProps<{ flow: Flow; scenario: Scenario; now: Snapshot; before: Snapshot | null }>()

const primaryId = computed(() => props.flow.lifecycles.find((l) => l.primary)?.id)
const lifecycleName = (id: string) => props.flow.lifecycles.find((l) => l.id === id)?.name ?? id
const exampleName = (id?: string) => (id ? props.scenario.examples.find((e) => e.id === id)?.name ?? id : '')
const exampleChanged = (id: string) => !!props.before && props.before.examples[id] !== props.now.examples[id]

// Everything but the primary lifecycle, grouped by the example it belongs to, then by lifecycle.
const rows = computed(() => {
  const objs = [...props.now.objects.values()].filter((o) => o.lifecycle !== primaryId.value)
  const subjects: string[] = []
  for (const o of objs) if (!subjects.includes(o.subject ?? '')) subjects.push(o.subject ?? '')
  const lcOrder = props.flow.lifecycles.map((l) => l.id)
  return objs
    .sort((a, b) =>
      subjects.indexOf(a.subject ?? '') - subjects.indexOf(b.subject ?? '') ||
      lcOrder.indexOf(a.lifecycle) - lcOrder.indexOf(b.lifecycle) ||
      a.order - b.order)
    .map((o) => {
      const p = props.before?.objects.get(o.id)
      return { ...o, changed: !p || JSON.stringify(p) !== JSON.stringify(o) }
    })
})
</script>

<template>
  <div v-if="scenario.examples.length" class="fv-panel fv-card">
    <p class="fv-eyebrow">Examples</p>
    <div class="fv-examples">
      <div v-for="e in scenario.examples" :key="e.id" :class="{ changed: exampleChanged(e.id) }">
        <b>{{ e.name }}</b><small>{{ now.examples[e.id] }}</small>
      </div>
    </div>
  </div>

  <div class="fv-panel fv-card">
    <p class="fv-eyebrow">State of everything else</p>
    <div class="fv-tblwrap">
      <table>
        <thead><tr><th>For</th><th>What</th><th>State</th></tr></thead>
        <tbody>
          <tr v-for="o in rows" :key="o.id" :class="{ old: o.superseded, changed: o.changed }">
            <td>{{ exampleName(o.subject).split(' · ')[0] || '—' }}</td>
            <td>{{ o.id }}<span class="reason">{{ lifecycleName(o.lifecycle) }}{{ o.label ? ' · ' + o.label : '' }}{{ o.superseded ? ' · earlier attempt, kept' : '' }}</span></td>
            <td><span class="fv-pill" :class="`t-${toneOf(flow.lifecycles, o.lifecycle, o.state)}`">{{ o.state }}</span><span v-if="o.note" class="reason">{{ o.note }}</span></td>
          </tr>
          <tr v-if="!rows.length"><td colspan="3" class="none">Nothing tracked yet.</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
