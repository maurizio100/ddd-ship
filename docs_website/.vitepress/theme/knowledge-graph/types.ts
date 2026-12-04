export type NodeType =
  | 'context' | 'decision' | 'message' | 'term' | 'flow' | 'party'
  | 'component' | 'adr' | 'arc42' | 'doc'

export interface GraphNode {
  id: string
  type: NodeType
  label: string
  path?: string
  anchor?: string
  text?: string
  status?: string
  kind?: string
  scenarios?: string[]
  aliases?: string[]
  shared?: boolean
}

export interface GraphEdge {
  source: string
  target: string
  type: string
  basis: 'declared' | 'inferred'
  pattern?: string
}

export interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}
