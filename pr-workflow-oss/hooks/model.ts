import type { Autonomy, BabysitState, CodeRabbitMode, Entry, Tab, View } from '../types'

export const SCHEMA_VERSION = 1
export const STATE_DIR = '.cache/babysit-pr'

const HOUR_MS = 3_600_000
const STALE_MS = 24 * HOUR_MS
// A live watcher rewrites a WAITING file at least every 10 minutes, so two hours of silence means it died.
const SILENT_MS = 2 * HOUR_MS
const ORDER: readonly BabysitState[] = ['BLOCKED', 'EXHAUSTED', 'WAITING', 'READY', 'CLOSED']

const isState = (value: unknown): value is BabysitState =>
  typeof value === 'string' && (ORDER as readonly string[]).includes(value)

const whole = (value: unknown): number =>
  typeof value === 'number' && Number.isFinite(value) ? Math.max(0, Math.floor(value)) : 0

const words = (value: unknown): string => (typeof value === 'string' ? value : '')

const optionalWords = (value: unknown): string | undefined => (words(value) === '' ? undefined : words(value))

const optionalTime = (value: unknown): number | undefined => (whole(value) === 0 ? undefined : whole(value))

const optionalFlag = (value: unknown): boolean | undefined => (typeof value === 'boolean' ? value : undefined)

const REPO = /^[A-Za-z0-9][A-Za-z0-9-]*\/[A-Za-z0-9._-]+$/

// The values reach a command line, so anything outside these lists is dropped.
const AUTONOMY: readonly Autonomy[] = ['off', 'low', 'medium', 'high']
const CODERABBIT: readonly CodeRabbitMode[] = ['ask', 'auto']

const oneOf = <T extends string>(allowed: readonly T[], value: unknown): T | undefined =>
  allowed.find(a => a === value)

const jsonOrUndefined = (raw: string): unknown => {
  try {
    return JSON.parse(raw)
  } catch {
    return undefined
  }
}

const MERGES = /--autonomy max\b|(?<![\w/.-])merge-approved(?![\w#/-])/

const watchModeOf = (prompt: string): Entry['watchMode'] => {
  if (prompt === '') return undefined
  return MERGES.test(prompt) ? 'merge' : 'plain'
}

const entryOf = (o: Record<string, unknown>, state: BabysitState): Entry => ({
  repo: words(o.repo),
  pr: whole(o.pr),
  state,
  cycle: whole(o.cycle),
  cycles: whole(o.cycles),
  pass: whole(o.pass),
  fail: whole(o.fail),
  pending: whole(o.pending),
  openThreads: whole(o.openThreads),
  nextReviewAt: optionalTime(o.nextReviewAt),
  next: optionalWords(o.next),
  autonomy: oneOf(AUTONOMY, o.autonomy),
  coderabbit: oneOf(CODERABBIT, o.coderabbit),
  watch: optionalFlag(o.watch),
  maintainer: o.maintainer === true,
  watchMode: watchModeOf(words(o.watchPrompt)),
  watchSession: optionalWords(o.watchSession),
  watchError: optionalWords(o.watchError),
  updatedAt: whole(o.updatedAt),
})

/** Parses one state file's text; anything that is not a version-1 entry with an `owner/repo`, a PR and a known state is dropped. */
export function parseEntry(raw: string): Entry | undefined {
  const json = jsonOrUndefined(raw)
  if (typeof json !== 'object' || json === null) return undefined
  const o = json as Record<string, unknown>
  const { state } = o
  const valid = o.v === SCHEMA_VERSION && whole(o.pr) > 0 && REPO.test(words(o.repo))
  return valid && isState(state) ? entryOf(o, state) : undefined
}

const LIFETIME_MS: Readonly<Record<BabysitState, number>> = {
  BLOCKED: STALE_MS,
  EXHAUSTED: STALE_MS,
  READY: STALE_MS,
  WAITING: SILENT_MS,
  CLOSED: HOUR_MS,
}

const lifetimeOf = (e: Entry): number => (e.state === 'WAITING' && e.watch === false ? STALE_MS : LIFETIME_MS[e.state])

const isFresh = (e: Entry, now: number): boolean => now - e.updatedAt < lifetimeOf(e)

const rank = (e: Entry): number => ORDER.indexOf(e.state)

/** Drops stale entries and orders the rest by what needs a person first. */
export function visible(entries: readonly Entry[], now: number): Entry[] {
  return entries
    .filter(e => isFresh(e, now))
    .toSorted((a, b) => rank(a) - rank(b) || a.repo.localeCompare(b.repo) || a.pr - b.pr)
}

export function untilText(at: number | undefined, now: number): string | undefined {
  if (at === undefined) return undefined
  const minutes = Math.ceil((at - now) / 60_000)
  return minutes <= 0 ? 'CodeRabbit window open' : `CodeRabbit in ${minutes}m`
}

export const repoName = (repo: string): string => repo.split('/').at(-1) ?? repo

export const labelOf = (e: Entry): string => `${repoName(e.repo)}#${e.pr}`

const cycleText = (e: Entry): string => (e.cycles > 0 ? ` ${e.cycle}/${e.cycles}` : '')

/** Display text for the age of the state file; a future `updatedAt` yields `clock skew`. */
export function ageText(updatedAt: number, now: number): string {
  const minutes = Math.floor((now - updatedAt) / 60_000)
  if (minutes < 0) return 'clock skew'
  if (minutes < 1) return 'updated now'
  return minutes < 60 ? `updated ${minutes}m ago` : `updated ${Math.floor(minutes / 60)}h ago`
}

export const WAKE_COMMAND = 'babysit-pr-oss'

// The new run replaces a live watch, so it takes over the cycles that watch had left.
const wakeCycles = (e: Entry): number => (e.watch === true ? Math.max(1, e.cycles - e.cycle) : 1)

const hasLiveWatch = (e: Entry): boolean =>
  e.state === 'WAITING' && e.watch !== false && e.watchMode !== undefined && e.watchError === undefined

const brokenText = (e: Entry): string | undefined =>
  e.watchError === undefined ? undefined : `watch broken: ${e.watchError}`

/** The run control of an entry: its label, and whether this session may press it. */
export function runLabelOf(e: Entry, sessionId: string): { text: string; isButton: boolean } {
  if (!hasLiveWatch(e)) return { text: 'run now', isButton: true }
  if (e.watchSession !== undefined && e.watchSession !== sessionId) {
    return { text: 'watched in another session', isButton: false }
  }
  return { text: e.watchMode === 'merge' ? 'run now (may merge)' : 'run now', isButton: true }
}

/** The arguments of a run now press. A live watch is woken with `--wake`; otherwise a new run takes the cycles a live watch had left, and a flag the state file lacks falls back to autonomy off, CodeRabbit ask and no watch. A broken watch always restarts at autonomy off. */
export const wakeArgsOf = (e: Entry): string => {
  if (hasLiveWatch(e)) return `${e.repo}#${e.pr} --wake`
  const autonomy = e.watchError === undefined ? (e.autonomy ?? 'off') : 'off'
  const flags = `--autonomy ${autonomy} --coderabbit ${e.coderabbit ?? 'ask'}`
  const switches = `${e.maintainer ? ' --maintainer' : ''}${e.watch ? '' : ' --no-watch'}`
  return `${e.repo}#${e.pr} --cycles ${wakeCycles(e)} ${flags}${switches}`
}

/** The title row of an entry. */
export const titleOf = (e: Entry): string => `${labelOf(e)} ${e.state}${cycleText(e)}`

/** The detail rows of an entry: checks and threads, the review window, the next step. */
export function detailOf(e: Entry, now: number): string[] {
  const checks = `checks ${e.pass} pass, ${e.fail} fail, ${e.pending} pending`
  const threads = `${e.openThreads} open thread${e.openThreads === 1 ? '' : 's'}`
  const window = untilText(e.nextReviewAt, now)
  const next = e.next === undefined ? undefined : `next: ${e.next}`
  const rows = [`${checks} · ${threads} · ${ageText(e.updatedAt, now)}`, brokenText(e), window, next]
  return rows.filter(row => row !== undefined)
}

/** Rows one entry takes in the pane: the title row, the note row and a blank row. */
export const ENTRY_ROWS = 3
/** Rows the pane spends on the header and the `next page` row. */
const CONTROL_ROWS = 2

/** How many entries fit a pane body of `bodyRows` rows; one at least, so a squeezed pane still shows something. */
export const pageSizeOf = (bodyRows: number): number =>
  Math.max(1, Math.floor((whole(bodyRows) - CONTROL_ROWS) / ENTRY_ROWS))

/** Cuts text to `width` cells, ending in an ellipsis, so one entry row never wraps into two. Never splits a surrogate pair. */
export const clip = (text: string, width: number): string =>
  width <= 1 || text.length <= width ? text : `${text.slice(0, width - 1).replace(/[\uD800-\uDBFF]$/, '')}…`

/** The right-hand side of the title row: check counts, threads and the age of the file; the age goes first when `width` is short. */
export function summaryOf(e: Entry, now: number, width: number): string {
  const threads = `${e.openThreads} thread${e.openThreads === 1 ? '' : 's'}`
  const counts = `${e.pass}✓ ${e.fail}✗ ${e.pending}… · ${threads}`
  const full = `${counts} · ${ageText(e.updatedAt, now)}`
  if (full.length <= width) return full
  return width > 1 ? clip(counts, width) : ''
}

/** The note row: that the watch is broken and why, else the review window and the next step, joined; empty when none exists. */
export function noteOf(e: Entry, now: number): string {
  const parts = [untilText(e.nextReviewAt, now), e.next === undefined ? undefined : `next: ${e.next}`]
  return brokenText(e) ?? parts.filter(p => p !== undefined).join(' · ')
}

/** A merged or closed PR: it sits in the closed tab and has nothing left to wake. */
export const isClosed = (e: Entry): boolean => e.state === 'CLOSED'

const inTab = (entries: readonly Entry[], tab: Tab): Entry[] =>
  entries.filter(e => isClosed(e) === (tab === 'closed'))

/** Whether both lists hold the same PRs in the same order. */
export const isSameList = (a: readonly Entry[], b: readonly Entry[]): boolean =>
  a.length === b.length && a.every((e, i) => e.repo === b[i]?.repo && e.pr === b[i]?.pr)

export type Shown = {
  items: Entry[]
  /** Zero-based page `items` come from. */
  page: number
  /** Pages the view splits into; one at least. */
  pages: number
  /** The repos of the tab, in order; the pane cycles `all` then each of these. */
  repos: string[]
  /** The repo the view shows, undefined for all. */
  repo: string | undefined
  /** Zero-based place in the cycle `all`, `repos[0]`, `repos[1]`, and so on. */
  at: number
}

/** What the pane draws: one page of one tab, narrowed to one repo. A vanished repo falls back to all repos, a page past the end to the last. */
export function select(entries: readonly Entry[], view: View, size: number): Shown {
  const tab = inTab(entries, view.tab)
  const repos = [...new Set(tab.map(e => e.repo))]
  const repo = repos.find(r => r === view.repo)
  const shown = repo === undefined ? tab : tab.filter(e => e.repo === repo)

  const pages = Math.max(1, Math.ceil(shown.length / size))
  const page = Math.min(whole(view.page), pages - 1)
  const items = shown.slice(page * size, (page + 1) * size)

  return { items, page, pages, repos, repo, at: repo === undefined ? 0 : repos.indexOf(repo) + 1 }
}

/** The repo after `repo` in the cycle `all`, each repo, back to `all`; undefined is all. A repo not in `repos` goes back to all. */
export function nextRepo(repos: readonly string[], repo: string | undefined): string | undefined {
  if (repo === undefined) return repos[0]
  const at = repos.indexOf(repo)
  return at < 0 ? undefined : repos[at + 1]
}

/** The one-line status entry: the entry that needs a person most, and how many more are watched. */
export function statusOf(entries: readonly Entry[]): string | undefined {
  const [first, ...rest] = entries
  if (first === undefined) return undefined
  const more = rest.length === 0 ? '' : ` +${rest.length}`
  return `babysit ${titleOf(first)}${more}`
}
