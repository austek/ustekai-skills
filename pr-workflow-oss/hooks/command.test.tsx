import { expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

type On = Parameters<TestBody>[1]
type Harness = Parameters<TestBody>[0]

const NOW = 1_800_000_000_000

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

const run = (command: string) => ({ command, args: '', ...COMPOSER })

type Pane = { opens: number; closes: number; isPlaced: boolean }

type World = { now: number; listing: Error | undefined; clock?: Error; ui?: Error; registered?: string[]; timers?: number }

function stubFiles(on: On, files: Record<string, string>, world: World): void {
  on('env.get', () => ({ value: '/home/t' }))
  on('fs.exists', () => ({ value: true }))
  on('fs.list', () => {
    if (world.listing !== undefined) throw world.listing
    return { value: Object.keys(files).map(name => ({ name, kind: 'file', size: 1, mtimeMs: NOW, isLink: false })) }
  })
  on('fs.stat', () => ({ value: { kind: 'file', size: 1, mtimeMs: NOW, isLink: false } }))
  on('fs.read', (_, e) => ({ value: files[e.path.split('/').at(-1) ?? ''] ?? '' }))
}

function stubPane(on: On, placeable: boolean, world: World): Pane {
  const pane = { opens: 0, closes: 0, isPlaced: false }
  on('ui.open', () => {
    pane.opens += 1
    pane.isPlaced = placeable
    return { value: placeable ? { isPlaced: true } : { isPlaced: false, reason: 'no dock' } }
  })
  on('ui.close', () => {
    if (world.ui !== undefined) throw world.ui
    pane.closes += 1
    pane.isPlaced = false
    return { value: undefined }
  })
  on('ui.panes', () => ({
    value: [{ id: 'babysit-pane', title: 'Babysit', isShown: true, isFocused: false, isPlaced: pane.isPlaced }],
  }))
  return pane
}

function seed(on: On, files: Record<string, string>, placeable = true, world: World = { now: NOW, listing: undefined }): Pane {
  stubFiles(on, files, world)
  on('clock.now', () => {
    if (world.clock !== undefined) throw world.clock
    return { value: world.now }
  })
  on('clock.every', () => {
    world.timers = (world.timers ?? 0) + 1
    return { value: undefined }
  })
  on('command.register', (_, e) => {
    world.registered?.push(e.name)
    return { value: { command: e.name } }
  })
  on('ui.status', () => ({ value: undefined }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  return stubPane(on, placeable, world)
}

async function band($: Harness) {
  return $.ui.mount({
    plugin: 'pr-workflow-oss',
    component: 'AbovePrompt',
    surface: 'terminal',
    props: { hasSurvey: false },
  } as never)
}

test('a session opens the pane for a watched PR but not for closed PRs alone', async ($, on) => {
  const closed = JSON.stringify({ ...JSON.parse(FILE), state: 'CLOSED' })
  const pane = seed(on, { 'austek__dotfiles__97.json': closed })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(pane.opens).toBe(0)
})

test('a session with a watched PR opens the pane', async ($, on) => {
  const pane = seed(on, { 'austek__dotfiles__97.json': FILE })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(pane.opens).toBe(1)
})

test('with panel set to command a watched PR leaves the pane closed and the band offers it', { options: { panel: 'command' } }, async ($, on) => {
  const pane = seed(on, { 'austek__dotfiles__97.json': FILE })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  expect(pane.opens).toBe(0)

  const ui = await band($)
  expect(await ui.find({ type: 'Button', text: /show pane/ })).toBeDefined()
  await ui.unmount()

  expect((await $.command.run(run('babysit-panel'))).text).toContain('Babysit pane shown')
  expect(pane.opens).toBe(1)
})

test('with panel set to off nothing opens or polls and the state still prints', { options: { panel: 'off' } }, async ($, on) => {
  const world: World = { now: NOW, listing: undefined, registered: [], timers: 0 }
  const pane = seed(on, { 'austek__dotfiles__97.json': FILE }, true, world)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  expect(pane.opens).toBe(0)
  expect(world.timers).toBe(0)
  expect(world.registered).toEqual(['babysit-pane'])
  expect((await $.command.run(run('babysit-pane'))).text).toContain('dotfiles#97 BLOCKED 2/3')
  const ui = await band($)
  expect(await ui.find({ type: 'Text', text: /babysit dotfiles#97/ })).toBeUndefined()
  await ui.unmount()
})

test('babysit-pane only prints the state and leaves the pane alone', async ($, on) => {
  const pane = seed(on, { 'austek__dotfiles__97.json': FILE })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const opensAtStart = pane.opens
  const result = await $.command.run(run('babysit-pane'))
  expect(pane.opens).toBe(opensAtStart)
  expect(pane.closes).toBe(0)
  expect(result.text).toContain('dotfiles#97 BLOCKED 2/3')
  expect(result.text).toContain('next: approve the drafted fix')
  expect(result.text).not.toContain('pane hidden')
  expect(result.text).not.toContain('pane shown')
})

test('babysit-panel hides an open pane, shows it again, and prints the state both times', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': FILE })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const hidden = await $.command.run(run('babysit-panel'))
  expect(hidden.text).toContain('Babysit pane hidden')
  expect(hidden.text).toContain('dotfiles#97 BLOCKED 2/3')

  const shown = await $.command.run(run('babysit-panel'))
  expect(shown.text).toContain('Babysit pane shown')
})

test('with nothing watched the state command says so', async ($, on) => {
  seed(on, {})
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  expect((await $.command.run(run('babysit-pane'))).text).toContain('No PR is being watched.')
})

test('the band shows the status and a show-pane button only while the pane is hidden', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': FILE })
  on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine band</Text>
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const whileShown = await band($)
  expect(await whileShown.find({ type: 'Text', text: /engine band/ })).toBeDefined()
  expect(await whileShown.find({ type: 'Text', text: /babysit dotfiles#97/ })).toBeUndefined()
  await whileShown.unmount()

  await $.command.run(run('babysit-panel'))
  const whileHidden = await band($)
  expect(await whileHidden.find({ type: 'Text', text: /babysit dotfiles#97 BLOCKED 2\/3/ })).toBeDefined()
  expect(await whileHidden.find({ type: 'Button', text: /show pane/ })).toBeDefined()
  await whileHidden.unmount()
})

test('the band stays visible when the surface does not place the pane', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': FILE }, false)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const ui = await band($)
  expect(await ui.find({ type: 'Button', text: /show pane/ })).toBeDefined()
  await ui.unmount()
})

test('the toggle does not report a pane that no surface placed as shown', async ($, on) => {
  seed(on, { 'austek__dotfiles__97.json': FILE }, false)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  expect((await $.command.run(run('babysit-panel'))).text).toMatch(/^Babysit pane not shown\n/)
})

test('a pane placed later is picked up, so the toggle hides it', async ($, on) => {
  const pane = seed(on, { 'austek__dotfiles__97.json': FILE }, false)
  on('ui.render', { component: 'AbovePrompt' }, ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine band</Text>
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  pane.isPlaced = true
  const result = await $.command.run(run('babysit-panel'))
  expect(result.text).toContain('Babysit pane hidden')
  expect(pane.closes).toBe(1)
})

test('the state command prints the last read state when the state folder cannot be read', async ($, on) => {
  const world: World = { now: NOW, listing: undefined }
  seed(on, { 'austek__dotfiles__97.json': FILE }, true, world)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  world.listing = new Error('EACCES')
  expect((await $.command.run(run('babysit-pane'))).text).toContain('dotfiles#97 BLOCKED 2/3')
})

test('both commands report an engine failure instead of throwing', async ($, on) => {
  const world: World = { now: NOW, listing: undefined }
  seed(on, { 'austek__dotfiles__97.json': FILE }, true, world)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  world.clock = new Error('clock gone')
  expect((await $.command.run(run('babysit-pane'))).text).toMatch(/^Could not run \/babysit-pane: .*clock\.now/)
  expect((await $.command.run(run('babysit-panel'))).text).toMatch(
    /^Babysit pane hidden\nCould not run \/babysit-panel: .*clock\.now/,
  )
})

test('a toggle that cannot reach the pane reports the failure', async ($, on) => {
  const world: World = { now: NOW, listing: undefined }
  seed(on, { 'austek__dotfiles__97.json': FILE }, true, world)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  world.ui = new Error('pane gone')
  expect((await $.command.run(run('babysit-panel'))).text).toMatch(/^Could not run \/babysit-panel: .*ui\.close/)
})

test('an entry that goes stale while the state folder cannot be read leaves the band', async ($, on) => {
  const world: World = { now: NOW, listing: undefined }
  const waiting = JSON.stringify({ ...JSON.parse(FILE), state: 'WAITING' })
  seed(on, { 'austek__dotfiles__97.json': waiting }, false, world)
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  world.listing = new Error('EACCES')
  world.now = NOW + 3 * 3_600_000
  const ui = await band($)
  expect(await ui.find({ type: 'Text', text: /babysit dotfiles#97/ })).toBeUndefined()
  await ui.unmount()
})
