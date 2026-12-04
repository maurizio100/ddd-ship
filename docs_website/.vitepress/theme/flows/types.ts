export type Kind = 'context' | 'actor' | 'shared' | 'foreign' | 'part'
export type MessageKind = 'command' | 'query' | 'event' | 'reply'
export type Tone = 'neutral' | 'pending' | 'ok' | 'bad'

export interface Participant { id: string; name: string; kind: Kind; note?: string; at: [number, number]; integration?: string }
export interface Lifecycle { id: string; name: string; context?: string; primary?: boolean; states: { name: string; tone: Tone }[] }
export interface Message { from: string; to: string; kind: MessageKind; text: string }
export interface Rule { source: string; quotes: string[]; text: string | null; marks: [number, number][]; link: string }
export interface Change {
  object?: string
  lifecycle?: string
  state?: string
  subject?: string
  label?: string
  note?: string
  superseded?: boolean
  example?: string
  detail?: string
}
export interface Step { title: string; narrative?: string; rules: Rule[]; messages: Message[]; changes: Change[] }
export interface Example { id: string; name: string; detail: string }
export interface Scenario { id: string; name: string; summary?: string; examples: Example[]; steps: Step[] }
export interface Flow {
  id: string
  kind: 'domain' | 'integration'
  back: { link: string; label: string }
  title: string
  summary?: string
  participants: Participant[]
  lifecycles: Lifecycle[]
  scenarios: Scenario[]
}
