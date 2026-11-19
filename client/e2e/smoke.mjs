// Visual smoke test: loads the world, exercises time/weather/movement, saves screenshots,
// and fails on any page error. Run with the dev server up:
//   npm run dev   (in another terminal)
//   npm run smoke [-- --out <dir>]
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
await page.waitForFunction(() => window.__world !== undefined)
const world = (fn, arg) => page.evaluate(fn, arg)
const settle = (ms = 1500) => page.waitForTimeout(ms)
const shot = (name) => page.screenshot({ path: join(out, `${name}.png`) })

// Freeze the clock so each shot shows the intended time.
await world(() => {
  const w = window.__world.getState()
  w.setTimeScale(0)
  w.setTimeOfDay(10)
  w.setWeather('clear')
  window.__world.setState({ overcast: 0 })
})
await settle(2500)
await shot('1-morning')

// Zoom in on his face.
await page.mouse.move(640, 400)
for (let i = 0; i < 6; i++) await page.mouse.wheel(0, -300)
await settle(1200)
await shot('2a-face-content')
for (const e of ['happy', 'curious', 'sleepy', 'surprised']) {
  await world((x) => window.__world.getState().showExpression(x, 10), e)
  await settle(900)
  await shot(`2b-face-${e}`)
}
await world(() => window.__world.getState().showExpression('content', 0.01))
for (let i = 0; i < 6; i++) await page.mouse.wheel(0, 300)
await settle(800)

// Walk somewhere and confirm he actually moved.
const before = await world(() => ({ ...window.__world.getState().body }))
await world(() => window.__world.getState().walkTo({ x: 3, z: 2 }))
await settle(1200)
await shot('3-walking')
await settle(3000)
const after = await world(() => ({ ...window.__world.getState().body }))
const moved = Math.hypot(after.x - before.x, after.z - before.z)
if (moved < 1) errors.push(`turtle did not walk (moved ${moved.toFixed(2)})`)

await world(() => {
  window.__world.getState().setTimeOfDay(18.2)
})
await settle()
await shot('4-sunset')

await world(() => {
  window.__world.getState().setWeather('rain')
  window.__world.setState({ overcast: 0.85, timeOfDay: 14 })
})
await settle()
await shot('5-rain')

await world(() => {
  window.__world.getState().setWeather('clear')
  window.__world.setState({ overcast: 0, timeOfDay: 23 })
})
await settle()
await shot('6-night')

await browser.close()
if (errors.length) {
  console.error('SMOKE FAILED\n' + errors.join('\n'))
  process.exit(1)
}
console.log(`smoke ok · moved ${moved.toFixed(2)} units · screenshots in ${out}`)
