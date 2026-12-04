<script setup lang="ts">
import { computed } from 'vue'
import { withBase } from 'vitepress'
import type { Flow, Scenario, Step } from './types.ts'
import { segments } from './rules.ts'
import { KIND_NAME } from './view.ts'

const props = defineProps<{ flow: Flow; scenario: Scenario; step: Step; stIdx: number }>()

const names = computed(() => Object.fromEntries(props.flow.participants.map((p) => [p.id, p.name])))
const ruleLabel = computed(() => (props.flow.kind === 'integration' ? 'Integration doc' : 'Business rule'))
const notFoundIn = (source: string) => (props.flow.kind === 'integration' ? source : `${source}'s business decisions`)
</script>

<template>
  <div class="fv-panel fv-card">
    <p class="fv-eyebrow">{{ scenario.name }} · step {{ stIdx + 1 }} of {{ scenario.steps.length }}</p>
    <h2 class="fv-step-title">{{ step.title }}</h2>
    <p class="fv-step-desc">{{ step.narrative }}</p>
    <div v-for="(r, i) in step.rules" :key="i" class="fv-rule" :class="{ missing: !r.text }">
      <b>{{ ruleLabel }} · <a :href="withBase(r.link)">{{ r.source }}</a></b>
      <span v-if="r.text" class="fv-ruletext"><span v-for="(g, j) in segments(r.text, r.marks)" :key="j" :class="{ hit: g.hit }">{{ g.t }}</span></span>
      <span v-else>Not found in {{ notFoundIn(r.source) }}: “{{ r.quotes.join('” · “') }}”</span>
    </div>
    <ol class="fv-flows">
      <li v-for="(m, k) in step.messages" :key="k">
        <span class="n" :class="`bg-${m.kind}`">{{ k + 1 }}</span>
        <span><span class="who">{{ names[m.from] }} → {{ names[m.to] }}</span><span class="kind" :class="`tx-${m.kind}`">{{ KIND_NAME[m.kind] }}</span><br />{{ m.text }}</span>
      </li>
      <li v-if="!step.messages.length" class="none">No message crosses a boundary in this step.</li>
    </ol>
  </div>
</template>
