import type { MessageKind } from './types.ts'

export const MESSAGE_KINDS: MessageKind[] = ['command', 'query', 'event', 'reply']
export const KIND_NAME: Record<MessageKind, string> = { command: 'command', query: 'query', event: 'event', reply: 'answer' }
export const dash = (k: MessageKind) => (k === 'reply' ? '6 4' : k === 'event' ? '2 4' : undefined)
export const clip = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + '…' : s)
export const fitText = (s: string, w: number) => (s.length * 7.4 > w ? w : undefined)
export const reducedMotion = () => typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
