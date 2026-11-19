// Visual smoke test against the real stack. Needs both running:
//   server: uvicorn app.main:app --port 8000     (from server/)
//   client: npm run dev                           (from client/)
// Then: npm run smoke [-- --out <dir>]
//
// Loads the world, confirms it's connected to the server, exercises time/weather/movement
// through server commands, saves screenshots, and fails on any page error.
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { chromium } from 'playwright'

const url = process.env.SMOKE_URL ?? 'http://localhost:5173'
const outIdx = process.argv.indexOf('--out')
const out = outIdx > 0 ? process.argv[outIdx + 1] : 'e2e/screenshots'
mkdirSync(out, { recursive: true })

const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await browser.newPage({ viewport: { width: 1280, height: 800 } })
const errors = []
page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`))
page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`))

await page.goto(url)
await page.waitForSelector('canvas')
await page.waitForFunction(() => window.__world?.getState().status === 'online', null, { timeout: 15000 })
await page.waitForFunction(() => window.__world.getState().objects.length > 0)

const world = (fn, arg) => page.evaluate(fn, arg)
const settle = (ms = 1500) => page.waitForTimeout(ms)
const shot = (name) => page.screenshot({ path: join(out, `${name}.png`) })
const setScene = (hours, weather) =>
  world(
    ([h, w]) => {
      const s = window.__world.getState()
      s.setTimeScale(0)
      s.setTimeOfDay(h)
      s.setWeather(w, true)
    },
    [hours, weather],
  )

await setScene(10, 'clear')
await settle(2500)
await shot('1-morning')

// Walk somewhere and confirm the server moved him and the client followed.
const before = await world(() => ({ ...window.__world.getState().body }))
await world((b) => window.__world.getState().walkTo({ x: b.x + 3, z: b.z + 2 }), before)
await settle(1200)
await shot('2-walking')
await settle(3500)
const after = await world(() => ({ ...window.__world.getState().body }))
const moved = Math.hypot(after.x - before.x, after.z - before.z)
if (moved < 1) errors.push(`turtle did not walk (moved ${moved.toFixed(2)})`)

// Visit the nearest flower: he should walk over and sniff it.
const flowerId = await world(() => {
  const s = window.__world.getState()
  const flowers = s.objects.filter((o) => o.kind === 'flower')
  flowers.sort((a, b) => Math.hypot(a.x - s.body.x, a.z - s.body.z) - Math.hypot(b.x - s.body.x, b.z - s.body.z))
  s.visit(flowers[0])
  return flowers[0].id
})
await page
  .waitForFunction(() => window.__world.getState().activity === 'Smelling a flower', null, { timeout: 20000 })
  .catch(() => errors.push(`never reached flower ${flowerId}`))
await settle(500)
await shot('3-sniffing-flower')

await setScene(18.2, 'clear')
await settle()
await shot('4-sunset')

await setScene(14, 'rain')
await settle()
await shot('5-rain')

await setScene(23, 'clear')
await settle()
await shot('6-night')

// Leave the world in a normal state for whoever opens it next.
await world(() => {
  const s = window.__world.getState()
  s.setTimeScale(1 / 60)
  s.setAutoWeather(true)
})
await settle(300)

await browser.close()
if (errors.length) {
  console.error('SMOKE FAILED\n' + errors.join('\n'))
  process.exit(1)
}
console.log(`smoke ok · moved ${moved.toFixed(2)} units · screenshots in ${out}`)
