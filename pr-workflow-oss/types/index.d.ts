export type BabysitState = 'BLOCKED' | 'EXHAUSTED' | 'WAITING' | 'READY' | 'CLOSED'

export type Autonomy = 'off' | 'low' | 'medium' | 'high'

export type CodeRabbitMode = 'ask' | 'auto'

export type Entry = {
  repo: string
  pr: number
  state: BabysitState
  cycle: number
  cycles: number
  pass: number
  fail: number
  pending: number
  openThreads: number
  nextReviewAt?: number
  next?: string
  autonomy?: Autonomy
  coderabbit?: CodeRabbitMode
  watch?: boolean
  maintainer?: boolean
  watchMode?: 'plain' | 'merge'
  watchSession?: string
  watchError?: string
  updatedAt: number
}

export type Tab = 'open' | 'closed'

/** What the pane shows: one tab, one repo (none for all) and a zero-based page. */
export type View = { tab: Tab; repo?: string; page: number }

declare module 'claude-code' {
  interface PluginState {
    'pr-workflow-oss': { entries: Shaped<Entry[]>; isPaneShown: boolean; view: Shaped<View> }
  }
}
