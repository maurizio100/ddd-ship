<script setup lang="ts">
import { computed } from 'vue'
import type { Lifecycle } from './types.ts'
import type { Snapshot } from './snapshots.ts'

const props = defineProps<{ primary?: Lifecycle; now: Snapshot }>()

const current = computed(() => [...props.now.objects.values()].find((o) => o.lifecycle === props.primary?.id))
const trail = computed(() => props.now.trail.filter((s, i, a) => i === 0 || a[i - 1] !== s))
</script>

<template>
  <div class="fv-panel fv-card">
    <p class="fv-eyebrow">{{ primary ? primary.name + ' status' : 'Status' }}</p>
    <template v-if="primary && current">
      <div class="fv-statusrow">
        <template v-for="(s, i) in primary.states" :key="s.name">
          <span class="fv-chip" :class="{ seen: trail.includes(s.name), cur: current.state === s.name, [`t-${s.tone}`]: current.state === s.name }">{{ s.name }}</span>
          <span v-if="i < primary.states.length - 1" class="fv-arrow">→</span>
        </template>
      </div>
      <div class="fv-trail">Path so far: {{ trail.join(' → ') }}</div>
    </template>
    <p v-else class="none">{{ primary ? 'Nothing in this scenario has a ' + primary.name + ' yet.' : 'This flow tracks no status.' }}</p>
  </div>
</template>
