import { computed, ref, type Ref } from 'vue'
import { reducedMotion } from './view.ts'

// Steps through a scenario: the current step's messages fly in one by one, and Play advances on its own.
export function useFlowPlayer(stIdx: Ref<number>, stepCount: () => number, messageCount: () => number) {
  const shown = ref(0)
  const moving = ref<{ k: number; p: number } | null>(null)
  const playing = ref(false)
  let token = 0
  let playTimer: ReturnType<typeof setTimeout> | null = null

  function animate(on = true) {
    const t = ++token
    const n = messageCount()
    moving.value = null
    if (!on || reducedMotion()) { shown.value = n; return }
    shown.value = 0
    let k = 0
    const runOne = () => {
      if (t !== token || k >= n) return
      const t0 = performance.now()
      const frame = (ts: number) => {
        if (t !== token) return
        const p = Math.min(1, (ts - t0) / 650)
        moving.value = { k, p: p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2 }
        if (p < 1) requestAnimationFrame(frame)
        else { moving.value = null; k++; shown.value = k; setTimeout(runOne, 280) }
      }
      requestAnimationFrame(frame)
    }
    setTimeout(runOne, 250)
  }

  function stop() { if (playTimer) clearTimeout(playTimer); playTimer = null; playing.value = false }
  function tick() {
    playTimer = setTimeout(() => {
      if (stIdx.value < stepCount() - 1) { stIdx.value++; tick() } else stop()
    }, Math.max(3500, messageCount() * 950 + 1800))
  }
  function togglePlay() {
    if (playing.value) return stop()
    if (stIdx.value >= stepCount() - 1) stIdx.value = 0
    playing.value = true
    tick()
  }
  const go = (i: number) => { stop(); stIdx.value = i }
  const prev = () => { stop(); if (stIdx.value > 0) stIdx.value-- }
  const next = () => { stop(); if (stIdx.value < stepCount() - 1) stIdx.value++ }
  const dispose = () => { token++; stop() }

  return { shown, moving, playing, settled: computed(() => shown.value >= messageCount()), animate, togglePlay, stop, go, prev, next, dispose }
}
