import { expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

const NOW = 1_800_000_000_000

const PANE = {
  plugin: 'pr-workflow-oss',
  component: 'Pane',
  requestId: 'babysit-pane',
  props: {
    title: 'Babysit',
    isFocused: false,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 20 },
    view: {},
  },
} as const

const FILE = JSON.stringify({
  v: 1,
  repo: 'austek/dotfiles',
  pr: 97,
  state: 'BLOCKED',
  cycle: 2,
  cycles: 3,
  head: '594fe7f',
  pass: 8,
  fail: 1,
  pending: 0,
  openThreads: 3,
  next: 'approve the drafted fix',
  updatedAt: NOW - 60_000,
})

const COMPOSER = { origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } } as const

const printState = { command: 'babysit-pane', args: '', ...COMPOSER }

function seed(on: Parameters<TestBody>[1], files: Record<string, string>, mtimeMs = NOW, sessionId = 'S1'): void {
  on('session.id', () => ({ value: sessionId }))
  on('env.get', () => ({ value: '/home/t' }))
  on('fs.exists', () => ({ value: true }))
  on('fs.list', () => ({
    value: Object.keys(files).map(name => ({ name, kind: 'file', size: 1, mtimeMs, isLink: false })),
  }))
  on('fs.stat', () => ({ value: { kind: 'file', size: 1, mtimeMs, isLink: false } }))
  on('fs.read', (_, e) => ({ value: files[e.path.split('/').at(-1) ?? ''] ?? '' }))
  on('clock.now', () => ({ value: NOW }))
  on('clock.every', () => ({ value: undefined }))
  on('command.register', () => ({ value: { command: 'babysit' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('ui.panes', () => ({ value: [] }))
  on('ui.status', () => ({ value: undefined }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
}

test('the pane lists a watched PR with its state and detail, on every surface', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': FILE, 'junk.json': 'not json', 'note.txt': 'x' })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  for (const surface of ['terminal', 'desktop', 'vscode', 'mobile'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    expect((await ui.find({ type: 'Text', text: /dotfiles#97 BLOCKED 2\/3/ }))?.text).toBe('dotfiles#97 BLOCKED 2/3')
    expect(await ui.find({ type: 'Text', text: /next: approve the drafted fix/ })).toBeDefined()
    await ui.unmount()
  }
})

test('run now submits the babysit prompt for that PR, and a CLOSED PR has no button', async ($, on) => {
  const closed = JSON.stringify({ ...JSON.parse(FILE), pr: 98, state: 'CLOSED' })
  seed(on, { 'austek__dotfiles__97.json': FILE, 'austek__dotfiles__98.json': closed })
  const ran: { command: string; args: string }[] = []
  on('command.run', (_, e) => {
    ran.push({ command: e.command, args: e.args })
    return { text: '' }
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'wake-austek/dotfiles#97' })
  const args = 'austek/dotfiles#97 --cycles 1 --autonomy off --coderabbit ask --no-watch'
  expect(ran).toEqual([{ command: 'babysit-pr-oss', args }])
  await ui.press({ key: 'closed' })
  expect(await ui.find({ type: 'Text', text: /dotfiles#98 CLOSED/ })).toBeDefined()
  expect(await ui.find({ type: 'Button', key: 'wake-austek/dotfiles#98' })).toBeUndefined()
  await ui.unmount()
})

const WATCHED = JSON.stringify({
  ...JSON.parse(FILE),
  state: 'WAITING',
  watch: true,
  watchSession: 'S1',
  watchPrompt: 'babysit-watch 0123456789abcdef austek/dotfiles#97: x merge-approved',
})

test('a merge-capable watch says so, wakes, and its note still fits one row', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': WATCHED })
  const ran: string[] = []
  on('command.run', (_, e) => {
    ran.push(e.args)
    return { text: '' }
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 40 } })
  expect((await ui.find({ type: 'Button', key: 'wake-austek/dotfiles#97' }))?.props.label).toBe('run now (may merge)')
  const note = await ui.find({ type: 'Text', text: /next: appr/ })
  expect(note?.text.length).toBeLessThanOrEqual(40 - 'run now (may merge)'.length - 5)
  await ui.press({ key: 'wake-austek/dotfiles#97' })
  expect(ran).toEqual(['austek/dotfiles#97 --wake'])
  await ui.unmount()
})

test('at the narrowest width the run control still fits one row', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': WATCHED })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 20 } })
  expect((await ui.find({ type: 'Button', key: 'wake-austek/dotfiles#97' }))?.props.label).toBe('run (may merge)')
  await ui.unmount()
})

test('at the narrowest width another session’s notice is cut to the row', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': WATCHED }, NOW, 'S2')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 20 } })
  expect((await ui.find({ type: 'Text', text: /watched in/ }))?.text).toBe('watched in another …')
  await ui.unmount()
})

test('another session’s watch has no button', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': WATCHED }, NOW, 'S2')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Button', key: 'wake-austek/dotfiles#97' })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /watched in another session/ })).toBeDefined()
  await ui.unmount()
})

test('a broken watch says so and its button starts a fresh run', async ($, on) => {
  const broken = JSON.stringify({ ...JSON.parse(WATCHED), watchError: 'no scheduled job' })
  seed(on, { 'austek__dotfiles__97.json': broken })
  const ran: string[] = []
  on('command.run', (_, e) => {
    ran.push(e.args)
    return { text: '' }
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /watch broken: no scheduled job/ })).toBeDefined()
  await ui.press({ key: 'wake-austek/dotfiles#97' })
  expect(ran).toEqual(['austek/dotfiles#97 --cycles 1 --autonomy off --coderabbit ask'])
  await ui.unmount()
})

test('run now that fails says why in a toast',async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': FILE })
  const toasts: string[] = []
  on('ui.toast', (_, e) => {
    toasts.push(e.text)
    return { value: undefined }
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  await ui.press({ key: 'wake-austek/dotfiles#97' })
  expect(toasts).toEqual(['Could not run /babysit-pr-oss: no implementation for command.run'])
  await ui.unmount()
})

test('a future updatedAt is capped at the file mtime, so the pane shows the real age', async ($, on) => {
  const future = JSON.stringify({ ...JSON.parse(FILE), updatedAt: NOW + 92 * 3_600_000 })
  seed(on, { 'austek__dotfiles__97.json': future }, NOW - 3 * 3_600_000)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 80 } })
  expect(await ui.find({ type: 'Text', text: /updated 3h ago/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /clock skew/ })).toBeUndefined()
  await ui.unmount()
})

test('a WAITING entry with a future updatedAt and a stale mtime is hidden', async ($, on) => {
  const waiting = JSON.stringify({ ...JSON.parse(FILE), state: 'WAITING', updatedAt: NOW + 92 * 3_600_000 })
  seed(on, { 'austek__dotfiles__97.json': waiting }, NOW - 3 * 3_600_000)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text' }))?.text).toBe('No PR is being watched.')
  await ui.unmount()
})

test('a title wider than the pane is cut to the width, so one entry keeps its rows', async ($, on) => {
  const long = JSON.stringify({ ...JSON.parse(FILE), repo: 'austek/infrastructure-modules-for-everyone' })
  seed(on, { 'austek__infrastructure-modules-for-everyone__97.json': long })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, bodyColumns: 30 } })
  const title = (await ui.find({ type: 'Text', text: /^infrastructure/ }))?.text ?? ''
  expect(title.length).toBe(30)
  expect(title.endsWith('…')).toBe(true)
  await ui.unmount()
})

test('with no state files the pane says nothing is watched', async ($, on) => {
  seed(on, {})
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect((await ui.find({ type: 'Text' }))?.text).toBe('No PR is being watched.')
  await ui.unmount()
})

const filed = (repo: string, pr: number, state: string): [string, string] => [
  `${repo.replace('/', '__')}__${pr}.json`,
  JSON.stringify({ ...JSON.parse(FILE), repo, pr, state }),
]

test('next page reaches the PRs that do not fit, with their run now button, then wraps', async ($, on) => {
  seed(on, Object.fromEntries([1, 2, 3, 4].map(pr => filed('austek/dotfiles', pr, 'BLOCKED'))))
  const ran: string[] = []
  on('command.run', (_, e) => {
    ran.push(e.args)
    return { text: '' }
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, scroll: { offset: 0, bodyRows: 12 } } })
  expect((await ui.find({ key: 'page' }))?.text).toMatch(/next page 1\/2/)

  await ui.press({ key: 'page' })
  expect((await ui.find({ key: 'page' }))?.text).toMatch(/next page 2\/2/)
  expect(await ui.find({ type: 'Text', text: /dotfiles#1 BLOCKED/ })).toBeUndefined()
  await ui.press({ key: 'wake-austek/dotfiles#4' })
  expect(ran).toEqual(['austek/dotfiles#4 --cycles 1 --autonomy off --coderabbit ask --no-watch'])

  await ui.press({ key: 'page' })
  expect(await ui.find({ type: 'Text', text: /dotfiles#1 BLOCKED/ })).toBeDefined()
  await ui.unmount()
})

test('the pane goes back to page 1 when the listed PRs change or a tab is picked', async ($, on) => {
  const files = Object.fromEntries([1, 2, 3, 4].map(pr => filed('austek/dotfiles', pr, 'BLOCKED')))
  seed(on, files)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, scroll: { offset: 0, bodyRows: 12 } } })
  const label = async () => (await ui.find({ key: 'page' }))?.text

  await ui.press({ key: 'page' })
  await $.command.run(printState)
  expect(await label()).toMatch(/next page 2\/2/)

  await ui.press({ key: 'closed' })
  await ui.press({ key: 'open' })
  expect(await label()).toMatch(/next page 1\/2/)

  await ui.press({ key: 'page' })
  delete files['austek__dotfiles__4.json']
  await $.command.run(printState)
  const [name, body] = filed('austek/dotfiles', 7, 'BLOCKED')
  files[name] = body
  await $.command.run(printState)
  expect(await label()).toMatch(/next page 1\/2/)
  await ui.unmount()
})

test('the pane pages by repo and keeps closed PRs on their own tab', async ($, on) => {
  const files = Object.fromEntries([
    ...[1, 2, 3, 4].map(pr => filed('austek/dotfiles', pr, 'BLOCKED')),
    filed('austek/ebbwise', 5, 'BLOCKED'),
    filed('austek/dotfiles', 6, 'CLOSED'),
  ])
  seed(on, files)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const tall = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, scroll: { offset: 0, bodyRows: 30 } } })
  expect(await tall.find({ type: 'Text', text: /dotfiles#4 BLOCKED/ })).toBeDefined()
  expect(await tall.find({ type: 'Text', text: /ebbwise#5 BLOCKED/ })).toBeDefined()
  expect(await tall.find({ key: 'page' })).toBeUndefined()
  await tall.unmount()

  const ui = await $.ui.mount({ ...PANE, surface: 'terminal', props: { ...PANE.props, scroll: { offset: 0, bodyRows: 12 } } })
  expect(await ui.find({ type: 'Text', text: /dotfiles#3 BLOCKED/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /dotfiles#4 BLOCKED/ })).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /dotfiles#6/ })).toBeUndefined()
  expect((await ui.find({ key: 'page' }))?.text).toMatch(/next page 1\/2/)
  expect((await ui.find({ key: 'repo' }))?.text).toMatch(/all 1\/3/)

  await ui.press({ key: 'page' })
  await ui.press({ key: 'repo' })
  expect((await ui.find({ key: 'page' }))?.text).toMatch(/next page 1\/2/)
  expect((await ui.find({ key: 'repo' }))?.text).toMatch(/dotfiles 2\/3/)
  expect(await ui.find({ type: 'Text', text: /ebbwise#5 BLOCKED/ })).toBeUndefined()

  await ui.press({ key: 'repo' })
  expect((await ui.find({ key: 'repo' }))?.text).toMatch(/ebbwise 3\/3/)
  expect(await ui.find({ type: 'Text', text: /ebbwise#5 BLOCKED/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /dotfiles#1 BLOCKED/ })).toBeUndefined()

  await ui.press({ key: 'repo' })
  expect((await ui.find({ key: 'repo' }))?.text).toMatch(/all 1\/3/)

  await ui.press({ key: 'closed' })
  expect((await ui.find({ key: 'closed' }))?.text).toMatch(/closed 1/)
  expect(await ui.find({ type: 'Text', text: /dotfiles#6 CLOSED/ })).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /ebbwise#5/ })).toBeUndefined()
  await ui.unmount()
})
