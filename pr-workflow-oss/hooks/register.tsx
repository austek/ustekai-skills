import { atom, read, update } from 'claude-code'
import type { ClientElements, EngineInterface, Register } from 'claude-code'

import type { BabysitState, Entry, Tab, View } from '../types'
import {
  clip,
  detailOf,
  isClosed,
  isSameList,
  nextRepo,
  noteOf,
  pageSizeOf,
  parseEntry,
  repoName,
  runLabelOf,
  select,
  STATE_DIR,
  statusOf,
  summaryOf,
  titleOf,
  visible,
  WAKE_COMMAND,
  wakeArgsOf,
} from './model'

const PANE = 'babysit-pane'
// `scripts/check_catalog.py` reads the `*_COMMAND` constants. Registration spells each literal for the plugin validator.
const STATUS_COMMAND = 'babysit-pane'
const TOGGLE_COMMAND = 'babysit-panel'
const POLL_MS = 10_000
// A terminal draws a Button's label inside `[ ]`.
const BRACKET_CELLS = 4
// Change the tag when an Entry's fields change: it declines what an earlier version stored.
const entries = atom({ plugin: 'pr-workflow-oss', key: 'entries' } as const, [], { shape: 'entries-4' })
const isPaneShown = atom({ plugin: 'pr-workflow-oss', key: 'isPaneShown' } as const, false)
const view = atom({ plugin: 'pr-workflow-oss', key: 'view' } as const, { tab: 'open', page: 0 }, { shape: 'view-4' })

type Panel = 'auto' | 'command' | 'off'

const panelOf = (value: unknown): Panel => (value === 'command' || value === 'off' ? value : 'auto')

const COLOR: Readonly<Record<BabysitState, string>> = {
  BLOCKED: 'error',
  EXHAUSTED: 'error',
  WAITING: 'warning',
  READY: 'success',
  CLOSED: 'inactive',
}

const chip = (label: string, isActive: boolean): string => (isActive ? `[${label}]` : label)

async function readEntries($: EngineInterface): Promise<Entry[]> {
  const home = await $.env.get('HOME')
  if (home === undefined) return []
  const dir = `${home}/${STATE_DIR}`
  if (!(await $.fs.exists(dir))) return []
  const names = (await $.fs.list(dir)).filter(f => f.kind === 'file' && f.name.endsWith('.json'))
  const parsed = await Promise.all(
    names.map(async f => {
      const raw = await $.fs.read(`${dir}/${f.name}`).catch(() => '')
      const entry = typeof raw === 'string' ? parseEntry(raw) : undefined
      if (entry === undefined) return undefined
      // Stat after the read: a file replaced in between can only make the mtime newer than the contents, which the cap tolerates.
      const stat = await $.fs.stat(`${dir}/${f.name}`).catch(() => undefined)
      return stat === undefined ? undefined : { ...entry, updatedAt: Math.min(entry.updatedAt, stat.mtimeMs) }
    }),
  )
  return parsed.filter(e => e !== undefined)
}

async function syncPane($: EngineInterface): Promise<void> {
  const pane = (await $.ui.panes()).find(p => p.id === PANE)
  await update($, isPaneShown, () => pane?.isPlaced === true)
}

async function refresh($: EngineInterface): Promise<number> {
  const now = await $.clock.now()
  const shown = visible(await readEntries($), now)
  const before = await read($, entries)
  await update($, entries, () => shown)
  // A page kept across a changed list can hide the entry that now ranks first.
  if (!isSameList(before, shown)) await update($, view, v => ({ ...v, page: 0 }))
  await syncPane($)
  return shown.filter(e => !isClosed(e)).length
}

async function freshEntries($: EngineInterface): Promise<Entry[]> {
  return visible(await read($, entries), await $.clock.now())
}

async function setPane($: EngineInterface, shown: boolean): Promise<void> {
  if (shown) await $.ui.open({ id: PANE, title: 'Babysit' })
  else await $.ui.close({ id: PANE })
  await syncPane($)
}

const errorText = (error: unknown): string => (error instanceof Error ? error.message : String(error))

async function wake($: EngineInterface, entry: Entry): Promise<void> {
  await $.command
    .run({ command: WAKE_COMMAND, args: wakeArgsOf(entry) })
    .catch((error: unknown) => $.ui.toast(`Could not run /${WAKE_COMMAND}: ${errorText(error)}`))
}

type Ui = Pick<ClientElements, 'Box' | 'Button' | 'Text'>

function headerRow({ Box, Text }: Ui, entry: Entry, now: number, columns: number) {
  const title = titleOf(entry)
  return (
    <Box justifyContent="space-between">
      <Text color={COLOR[entry.state]} weight="bold">{clip(title, columns)}</Text>
      <Text dimColor>{summaryOf(entry, now, columns - title.length - 1)}</Text>
    </Box>
  )
}

type RunLabel = ReturnType<typeof runLabelOf>

const cellsOf = (run: RunLabel): number => run.text.length + (run.isButton ? BRACKET_CELLS : 0)

// An over-wide button must be the merge one: its short form keeps the warning, which clipping would cut.
function fitted(run: RunLabel, columns: number): RunLabel {
  if (cellsOf(run) <= columns) return run
  return { ...run, text: run.isButton ? 'run (may merge)' : clip(run.text, columns) }
}

function runControl($: EngineInterface, { Button, Text }: Ui, entry: Entry, run: RunLabel) {
  if (!run.isButton) return <Text dimColor>{run.text}</Text>
  return <Button key={`wake-${entry.repo}#${entry.pr}`} label={run.text} onPress={() => void wake($, entry)} />
}

function noteRow($: EngineInterface, ui: Ui, entry: Entry, now: number, columns: number, sessionId: string) {
  const { Box, Text } = ui
  const run = isClosed(entry) ? undefined : fitted(runLabelOf(entry, sessionId), columns)
  const room = run === undefined ? columns : columns - cellsOf(run) - 1
  return (
    <Box justifyContent="space-between">
      <Text dimColor>{room > 1 ? clip(`  ${noteOf(entry, now)}`, room) : ''}</Text>
      {run !== undefined && runControl($, ui, entry, run)}
    </Box>
  )
}

function entryRows($: EngineInterface, ui: Ui, entry: Entry, now: number, columns: number, sessionId: string) {
  const { Box } = ui
  return (
    <Box key={`${entry.repo}#${entry.pr}`} flexDirection="column" marginBottom={1}>
      {headerRow(ui, entry, now, columns)}
      {noteRow($, ui, entry, now, columns, sessionId)}
    </Box>
  )
}

async function stateText($: EngineInterface): Promise<string> {
  await refresh($).catch(() => 0)
  const now = await $.clock.now()
  const list = await freshEntries($)
  const rows = list.flatMap(entry => [titleOf(entry), ...detailOf(entry, now).map(row => `  ${row}`)])

  return (rows.length > 0 ? rows : ['No PR is being watched.']).join('\n')
}

const failureText = (command: string) => (error: unknown): string => `Could not run /${command}: ${errorText(error)}`

function toggleHeader(closing: boolean, placed: boolean): string {
  if (closing) return 'Babysit pane hidden'
  return placed ? 'Babysit pane shown' : 'Babysit pane not shown'
}

async function toggleText($: EngineInterface, arg: string | undefined): Promise<string> {
  await syncPane($)
  const closing = arg === 'close' || (arg !== 'open' && (await read($, isPaneShown)))
  await setPane($, !closing)
  const header = toggleHeader(closing, await read($, isPaneShown))

  return `${header}\n${await stateText($).catch(failureText(TOGGLE_COMMAND))}`
}

async function startPane($: EngineInterface, panel: Panel): Promise<void> {
  $.clock.every(POLL_MS, () => void refresh($).catch(() => undefined))
  if ((await refresh($)) > 0 && panel === 'auto') await setPane($, true)
}

export const register: Register = (on, options) => {
  const panel = panelOf(options.panel)

  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'babysit-pane', description: 'Print the state of the PRs babysit-pr-oss watches' })
    $.ui.status(undefined)
    if (panel !== 'off') {
      await $.command.register({ name: 'babysit-panel', description: 'Show or hide the babysit pane' })
      await startPane($, panel)
    }

    return next(e)
  })

  on('command.run', { command: 'babysit-pane' }, async $ => ({
    text: await stateText($).catch(failureText(STATUS_COMMAND)),
  }))

  if (panel === 'off') return

  on('command.run', { command: 'babysit-panel' }, async ($, e) => ({
    text: await toggleText($, e.args?.trim()).catch(failureText(TOGGLE_COMMAND)),
  }))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const line = statusOf((await freshEntries($)).filter(entry => !isClosed(entry)))
    if (e.props.hasSurvey || line === undefined || (await read($, isPaneShown))) return next(e)
    const { Box, Button, Text } = $.ui.resolve(e)

    return (
      <Box justifyContent="space-between">
        <Text dimColor>{line}</Text>
        <Button key="show" label="show pane" onPress={() => void setPane($, true)} />
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Button, Text } = $.ui.resolve(e)
    const all = await freshEntries($)
    const now = await $.clock.now()
    const current = await read($, view)
    const sessionId = await $.session.id()
    const columns = Math.max(20, Math.floor(e.props.bodyColumns))
    const { items, page, pages, repos, repo, at } = select(all, current, pageSizeOf(e.props.scroll.bodyRows))
    const go = (next: Partial<View>) => void update($, view, v => ({ ...v, ...next }))
    const openCount = all.filter(x => !isClosed(x)).length
    const tabs: readonly [Tab, string][] = [
      ['open', `open ${openCount}`],
      ['closed', `closed ${all.length - openCount}`],
    ]
    const repoLabel = `${repo === undefined ? 'all' : repoName(repo)} ${at + 1}/${repos.length + 1}`

    return (
      <Box flexDirection="column">
        <Box justifyContent="space-between">
          <Box columnGap={1}>
            {tabs.map(([tab, label]) => (
              <Button key={tab} label={chip(label, tab === current.tab)} onPress={() => go({ tab, repo: undefined, page: 0 })} />
            ))}
          </Box>
          <Box columnGap={1}>
            {repos.length > 1 && (
              <Button key="repo" label={repoLabel} onPress={() => go({ repo: nextRepo(repos, repo), page: 0 })} />
            )}
            <Button key="hide" label="hide" onPress={() => void setPane($, false)} />
          </Box>
        </Box>
        {items.length === 0 && <Text dimColor>{current.tab === 'open' ? 'No PR is being watched.' : 'No closed PR yet.'}</Text>}
        {items.map(entry => entryRows($, { Box, Button, Text }, entry, now, columns, sessionId))}
        {pages > 1 && (
          <Box>
            <Button key="page" label={`next page ${page + 1}/${pages}`} onPress={() => go({ page: (page + 1) % pages })} />
          </Box>
        )}
      </Box>
    )
  })
}
