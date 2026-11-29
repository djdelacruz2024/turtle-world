// End-to-end persistence test: kill the world server mid-walk with the page open,
// confirm the page notices, restart the server, and confirm the page reconnects to the
// same world (same objects, same turtle, a "woke_up" event logged).
//
// Needs the client dev server running (npm run dev). This script runs the world server
// itself, on a throwaway database:  npm run e2e:restart
import { spawn, execSync } from 'node:child_process'
import { mkdtempSync, openSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { chromium } from 'playwright'

const serverDir = resolve(import.meta.dirname, '../../server')
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const dir = mkdtempSync(join(tmpdir(), 'turtle-'))
const db = join(dir, 'restart.db')
const logPath = join(dir, 'server.log')
const failures = []
const check = (ok, msg) => ok || failures.push(msg)

function startServer() {
  const proc = spawn(python, ['-m', 'uvicorn', 'app.main:app', '--port', '8000'], {
    cwd: serverDir,
    env: { ...process.env, TURTLE_DB_PATH: db },
    stdio: ['ignore', openSync(logPath, 'a'), openSync(logPath, 'a')],
  })
  return proc
}

function killServer(proc) {
  if (process.platform === 'win32') execSync(`taskkill /pid ${proc.pid} /T /F`, { stdio: 'ignore' })
  else proc.kill('SIGKILL') // a crash, not a graceful shutdown: we rely on the periodic save
}

async function waitForHealth() {
  for (let i = 0; i < 60; i++) {
    try {
      if ((await fetch('http://localhost:8000/api/health')).ok) return
    } catch {}
    await new Promise((r) => setTimeout(r, 250))
  }
  throw new Error(`server did not come up. Log:\n${readFileSync(logPath, 'utf8')}`)
}

let server = startServer()
await waitForHealth()

const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await browser.newPage()
const state = () => page.evaluate(() => {
  const s = window.__world.getState()
  return { status: s.status, body: { ...s.body }, objects: s.objects.length, day: s.day, t: s.timeOfDay }
})

try {
  await page.goto(process.env.SMOKE_URL ?? 'http://localhost:5173')
  await page.waitForFunction(() => window.__world?.getState().status === 'online', null, { timeout: 15000 })
  await page.waitForFunction(() => window.__world.getState().objects.length > 0)

  // Hold still on his own so "did he resume the walk" is a clean check.
  await page.evaluate(() => window.__world.getState().setAutonomy(false))
  await page.evaluate(() => window.__world.getState().walkTo({ x: -6, z: 5 }))
  await page.waitForTimeout(7000) // longer than the 5s save interval
  const before = await state()

  killServer(server) // hard kill, mid-walk
  await page.waitForFunction(() => window.__world.getState().status === 'offline', null, { timeout: 10000 })
  console.log('server killed; page shows offline')

  server = startServer()
  await waitForHealth()
  await page.waitForFunction(() => window.__world.getState().status === 'online', null, { timeout: 15000 })
  await page.waitForTimeout(1500)
  const after = await state()
  console.log('server restarted; page reconnected')

  check(after.objects === before.objects, `object count changed ${before.objects} -> ${after.objects}`)
  // He keeps walking toward (-6, 5) after waking, so he must be at least as close as before.
  const dist = (b) => Math.hypot(b.x + 6, b.z - 5)
  check(dist(after.body) <= dist(before.body) + 0.5, `turtle lost progress: ${dist(before.body)} -> ${dist(after.body)}`)
  const events = await (await fetch('http://localhost:8000/api/events')).json()
  check(events.some((e) => e.kind === 'woke_up'), 'no woke_up event after restart')
  check(events.some((e) => e.kind === 'born'), 'born event missing: world was recreated')
} finally {
  await browser.close()
  killServer(server)
}

if (failures.length) {
  console.error('RESTART TEST FAILED\n' + failures.join('\n'))
  process.exit(1)
}
console.log('restart test ok')
