import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { defineLoader } from 'vitepress'
import type { Graph } from './types.ts'

// The graph is derived from docs/ at build time by the portal's copy of docs_graph.py, the same
// script the agents query, so the page and the command line show the same graph. Without python3
// the page shows an empty graph rather than failing the build.

declare const data: Graph
export { data }

const SCRIPT = fileURLToPath(new URL('../../../scripts/docs_graph.py', import.meta.url))
const DOCS = fileURLToPath(new URL('../../../../docs', import.meta.url))

export default defineLoader({
  watch: ['../../../../docs/**/*.md', '../../../../docs/**/*.json'],
  load(): Graph {
    try {
      const out = execFileSync('python3', [SCRIPT, '--docs', DOCS, 'build', '--stdout'], {
        encoding: 'utf-8',
        maxBuffer: 64 * 1024 * 1024,
      })
      return JSON.parse(out)
    } catch (e) {
      console.warn(`knowledge graph: could not run docs_graph.py (${(e as Error).message})`)
      return { nodes: [], edges: [] }
    }
  },
})
